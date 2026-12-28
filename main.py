"""CLI entry point for the Home Appliance Repair Voice AI Agent.

Usage:
    python main.py --demo         # Run full 10-visit + 4-waitlist simulation & all 8 test cases
    python main.py --tests        # Run and export the 8 required test cases only
    python main.py --interactive  # Interactive single-call simulator (text mode)
    python main.py --voice        # Interactive single-call simulator WITH real TTS + STT mic
    python main.py --wav FILE     # Process a spoken customer reply from a WAV audio file
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from rich.console import Console
from rich.table import Table

from data.mock_data import EIGHT_TEST_CASES, FULL_DAY_SCENARIOS, tomorrow_iso
from src.config import OUTPUTS_DIR
from src.db.mongo_repo import MongoRepo
from src.db.postgres_repo import PostgresRepo
from src.graph import CALL_PROMPT_TEXT, VoiceAgentGraph
from src.tracing import configure_langsmith_env, save_trace_json
from src.voice import VoiceIO

console = Console()


def _render_schedule_markdown(rows: List[Dict[str, Any]], backend_pg: str, backend_mongo: str, mongo_sample: Dict[str, Any], handoffs: List[Dict[str, Any]], double_booking_blocked: bool) -> str:
    lines = [
        "# Tomorrow's Technician Schedule & Database Demo Output",
        "",
        f"- **Visit Date:** `{tomorrow_iso()}`",
        f"- **Relational Backend:** `{backend_pg}` (enforces `UNIQUE(technician_id, visit_date, slot_label)`)",
        f"- **Document Backend:** `{backend_mongo}`",
        f"- **Double-Booking Constraint Test:** `{'PASSED — duplicate slot rejected by DB' if double_booking_blocked else 'FAILED'}`",
        "",
        "## SQL Query Output: Tomorrow's Schedule by Technician",
        "",
        "| Technician | Specialty | Time Slot | Customer | Appliance | Landmark | Source | One-Line Reason |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['technician_name']} | {r['specialty']} | `{r['time_slot']}` | {r['customer_name']} | "
            f"{r['appliance']} | {r['landmark']} | `{r['source']}` | {r['reason']} |"
        )

    lines += [
        "",
        "## MongoDB Query Output: Cases Sent to a Human (`db.call_logs.find({ sent_to_human: true })`)",
        "",
        "| Call ID | Visit | Customer | Priority | Status | Reason |",
        "|---|---|---|---|---|---|",
    ]
    for h in handoffs:
        lines.append(
            f"| `{h.get('call_id')}` | `{h.get('visit_id')}` | {h.get('customer_name')} | "
            f"**{h.get('human_priority')}** | `{h.get('final_status')}` | {h.get('human_reason')} |"
        )

    lines += [
        "",
        "## One Saved MongoDB Document (Sample)",
        "",
        "```json",
        json.dumps(mongo_sample, indent=2, ensure_ascii=False),
        "```",
        "",
    ]
    return "\n".join(lines)


def _test_double_booking_constraint(pg: PostgresRepo, rows: List[Dict[str, Any]]) -> bool:
    """Attempt to insert a duplicate (technician_id, visit_date, slot_label) and confirm DB rejects it."""
    if not rows:
        return False
    first = rows[0]
    techs = pg.get_technicians()
    tech = next((t for t in techs if t["name"] == first["technician_name"]), None)
    if not tech:
        return False
    try:
        pg.assign_schedule_slot(
            visit_date=first["visit_date"],
            slot_label=first["time_slot"],
            technician_id=tech["technician_id"],
            customer_id="C-001",
            visit_id="V-001",
            source_type="booked",
            decision_reason="Intentional duplicate booking test",
        )
        return False
    except Exception as exc:
        return isinstance(exc, sqlite3.IntegrityError) or "unique" in str(exc).lower() or "duplicate" in str(exc).lower()


def run_test_cases() -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    success_trace = None
    failed_trace = None

    for case in EIGHT_TEST_CASES:
        pg = PostgresRepo()
        mongo = MongoRepo()
        pg.reset_and_seed()
        mongo.reset()
        graph = VoiceAgentGraph(pg, mongo)

        visit = pg.get_visit(case["visit_id"])
        state, trace = graph.run_call(
            visit=visit,
            dtmf_digit=case["dtmf"],
            utterance=case["utterance"],
            channel="test_suite",
            force_slot_full=case["force_slot_full"],
            call_id=f"CALL-{case['case_id']}",
        )
        customer_after = pg.get_customer(case["customer_id"]) or {}
        if case["case_id"] == "TC-1":
            failed_trace = trace

        entry = {
            "case_id": case["case_id"],
            "title": case["title"],
            "dtmf": case["dtmf"],
            "utterance": case["utterance"],
            "final_status": state.get("final_status"),
            "call_outcome": state.get("call_outcome"),
            "sent_to_human": bool(state.get("sent_to_human", False)),
            "human_priority": state.get("human_priority"),
            "do_not_call_db": bool(customer_after.get("do_not_call", False)),
            "reply_message": state.get("reply_message"),
            "decision_reason": state.get("decision_reason"),
            "waitlist_promoted": state.get("waitlist_promoted"),
            "alternative_slots": state.get("alternative_slots", []),
            "extracted_json": state.get("extracted_details"),
            "expected": case["expected"],
        }
        results.append(entry)
        pg.close()
        mongo.close()

    # Export test results JSON + Markdown
    (OUTPUTS_DIR / "test_case_results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    md_lines = [
        "# Results for the 8 Required Test Cases",
        "",
        "| Case | Customer Behaviour | Final Status | Human? | One-Line Reason | Agent Reply |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        human_flag = f"YES ({r['human_priority']})" if r["sent_to_human"] else "No"
        md_lines.append(
            f"| **{r['case_id']}** | {r['title']} | `{r['final_status']}` | {human_flag} | "
            f"{r['decision_reason']} | {r['reply_message']} |"
        )
    (OUTPUTS_DIR / "test_case_results.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    if failed_trace:
        save_trace_json(failed_trace, "failed_trace.json")

    return results


def run_full_demo() -> None:
    ls_live = configure_langsmith_env()
    console.print(f"[bold cyan]HomeCare Voice AI Agent — Full Simulation[/bold cyan] (LangSmith Live={ls_live})")

    pg = PostgresRepo()
    mongo = MongoRepo()
    pg.reset_and_seed()
    mongo.reset()
    graph = VoiceAgentGraph(pg, mongo)

    success_trace = None
    for sc in FULL_DAY_SCENARIOS:
        visit = pg.get_visit(sc["visit_id"])
        state, trace = graph.run_call(
            visit=visit,
            dtmf_digit=sc["dtmf"],
            utterance=sc["utterance"],
            channel="voice_sim",
        )
        if sc["visit_id"] == "V-001":
            success_trace = trace

    if success_trace:
        save_trace_json(success_trace, "success_trace.json")

    schedule_rows = pg.get_schedule_by_technician(tomorrow_iso())
    handoffs = mongo.find_human_handoffs()
    all_logs = mongo.get_all_logs()
    sample_doc = next((d for d in all_logs if d.get("visit_id") == "V-006"), all_logs[0] if all_logs else {})
    double_booking_blocked = _test_double_booking_constraint(pg, schedule_rows)

    md = _render_schedule_markdown(schedule_rows, pg.backend, mongo.backend, sample_doc, handoffs, double_booking_blocked)
    (OUTPUTS_DIR / "tomorrow_schedule.md").write_text(md, encoding="utf-8")

    # Pretty console table
    table = Table(title=f"Tomorrow's Schedule ({tomorrow_iso()}) — {pg.backend} / {mongo.backend}")
    table.add_column("Technician", style="cyan")
    table.add_column("Slot", style="green")
    table.add_column("Customer")
    table.add_column("Appliance")
    table.add_column("Source", style="yellow")
    table.add_column("Reason")
    for r in schedule_rows:
        table.add_row(r["technician_name"], r["time_slot"], r["customer_name"], r["appliance"], r["source"], r["reason"])
    console.print(table)
    console.print(f"[green]Double-booking DB constraint check:[/green] {'BLOCKED duplicate slot (PASS)' if double_booking_blocked else 'FAIL'}")
    console.print(f"[yellow]Cases sent to human (Mongo query):[/yellow] {len(handoffs)}")

    pg.close()
    mongo.close()

    # Now run & export all 8 isolated test cases
    test_results = run_test_cases()
    t_table = Table(title="8 Required Test Cases")
    t_table.add_column("Case", style="bold")
    t_table.add_column("Behaviour")
    t_table.add_column("Status", style="cyan")
    t_table.add_column("Human?", style="red")
    t_table.add_column("Reason")
    for r in test_results:
        h = f"YES ({r['human_priority']})" if r["sent_to_human"] else "No"
        t_table.add_row(r["case_id"], r["title"], str(r["final_status"]), h, str(r["decision_reason"]))
    console.print(t_table)
    console.print("[bold green]Saved outputs to outputs/ and traces/![/bold green]")


def run_interactive(use_voice: bool = False, wav_file: str | None = None) -> None:
    pg = PostgresRepo()
    mongo = MongoRepo()
    pg.reset_and_seed()
    mongo.reset()
    graph = VoiceAgentGraph(pg, mongo)
    voice = VoiceIO(enable_tts=use_voice, enable_stt=use_voice)

    visit = pg.get_visit("V-001")
    console.print(f"\n[bold cyan]Calling {visit['customer_id']} ({visit['appliance']})...[/bold cyan]")
    console.print(f"Agent: {CALL_PROMPT_TEXT}")
    voice.speak(CALL_PROMPT_TEXT)

    dtmf = input("Enter DTMF key (1=confirm, 2=cancel, 3=reschedule, 7=wrong key, blank=no answer): ").strip()
    if not dtmf:
        dtmf = "NO_ANSWER"

    utterance = ""
    if dtmf in ("1", "2", "3"):
        follow = "Please tell us the appliance problem, address landmark, and preferred time slot (Hindi or English)."
        console.print(f"Agent: {follow}")
        voice.speak(follow)
        if wav_file:
            utterance = voice.transcribe_file(Path(wav_file)) or ""
            console.print(f"[dim]STT transcript from {wav_file}:[/dim] {utterance}")
        elif use_voice:
            heard = voice.listen_microphone()
            if heard:
                console.print(f"[dim]Heard (STT):[/dim] {heard}")
                utterance = heard
            else:
                utterance = input("Fallback text input: ").strip()
        else:
            utterance = input("Customer reply (Hindi/English): ").strip()

    state, trace = graph.run_call(visit, dtmf_digit=dtmf, utterance=utterance, channel="voice_live" if use_voice else "text_interactive")
    console.print(f"\n[bold green]Agent reply:[/bold green] {state.get('reply_message')}")
    voice.speak(state.get("reply_message", ""))
    console.print(f"[bold]Final status:[/bold] {state.get('final_status')}")
    console.print(f"[bold]Reason:[/bold] {state.get('decision_reason')}")
    if state.get("extracted_details"):
        console.print("[bold]Extracted JSON:[/bold]", state["extracted_details"])
    save_trace_json(trace, "interactive_trace.json")
    pg.close()
    mongo.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="HomeCare Appliance Repair Voice AI Agent")
    parser.add_argument("--demo", action="store_true", help="Run full 10-visit simulation + all 8 test cases")
    parser.add_argument("--tests", action="store_true", help="Run and export only the 8 test cases")
    parser.add_argument("--interactive", action="store_true", help="Run interactive text call simulator")
    parser.add_argument("--voice", action="store_true", help="Run interactive call simulator with TTS + mic STT")
    parser.add_argument("--wav", type=str, default=None, help="Transcribe customer utterance from a WAV file")
    args = parser.parse_args()

    if args.tests:
        run_test_cases()
    elif args.interactive or args.voice or args.wav:
        run_interactive(use_voice=args.voice, wav_file=args.wav)
    else:
        run_full_demo()


if __name__ == "__main__":
    main()
