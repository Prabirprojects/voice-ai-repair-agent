"""Interactive Web Control Center for HomeCare Voice AI Agent.

Launch with:
    python app.py
or double-click `start_demo.bat` — automatically opens http://localhost:8000
"""

from __future__ import annotations

import json
import sqlite3
import threading
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from data.mock_data import EIGHT_TEST_CASES, FULL_DAY_SCENARIOS, SLOTS, tomorrow_iso
from src.config import DATA_DIR, DOCS_DIR, OUTPUTS_DIR, ROOT_DIR, TRACES_DIR
from src.db.mongo_repo import MongoRepo
from src.db.postgres_repo import PostgresRepo
from src.graph import CALL_PROMPT_TEXT, VoiceAgentGraph
from src.rag import RepairFAQRAG
from src.tracing import configure_langsmith_env, save_trace_json

STATIC_DIR = ROOT_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="HomeCare Voice AI Agent — Control Center", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Single shared live state for the interactive demo
_pg = PostgresRepo()
_mongo = MongoRepo()
_pg.reset_and_seed()
_mongo.reset()
_graph = VoiceAgentGraph(_pg, _mongo)
_rag = RepairFAQRAG()
_langsmith_live = configure_langsmith_env()


class SimulateCallRequest(BaseModel):
    visit_id: str = "V-001"
    dtmf_digit: str = "1"
    utterance: str = ""
    force_slot_full: Optional[str] = None
    channel: str = "web_voice_studio"
    # Optional custom overrides so interviewer can test ANY appliance/address freely
    custom_appliance: Optional[str] = None
    custom_landmark: Optional[str] = None


class RAGQueryRequest(BaseModel):
    query: str


def _snapshot() -> Dict[str, Any]:
    vdate = tomorrow_iso()
    visits = _pg.get_all_visits()
    techs = _pg.get_technicians()
    waitlist = _pg.get_waiting_list(status="waiting")
    waitlist_assigned = _pg.get_waiting_list(status="assigned")
    schedule = _pg.get_schedule_by_technician(vdate)
    handoffs = _mongo.find_human_handoffs()
    logs = _mongo.get_all_logs()
    responses = _pg.get_all_call_responses()
    return {
        "visit_date": vdate,
        "slots": SLOTS,
        "backends": {
            "postgres": _pg.backend,
            "mongo": _mongo.backend,
            "llm_mode": _graph.extractor.mode,
            "langsmith_live": _langsmith_live,
        },
        "stats": {
            "total_visits": len([v for v in visits if not str(v["visit_id"]).startswith("V-WL-")]),
            "confirmed_or_rescheduled": len(schedule),
            "human_escalations": len(handoffs),
            "waitlist_waiting": len(waitlist),
            "waitlist_promoted": len(waitlist_assigned),
            "calls_logged": len(responses),
        },
        "technicians": techs,
        "visits": visits,
        "waitlist": waitlist + waitlist_assigned,
        "schedule": schedule,
        "handoffs": handoffs,
        "call_logs": logs[-25:][::-1],
        "prompt_text": CALL_PROMPT_TEXT,
    }


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    html = STATIC_DIR / "index.html"
    if not html.exists():
        raise HTTPException(status_code=404, detail="UI not found")
    return FileResponse(str(html))


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    return _snapshot()


@app.post("/api/reset")
def reset_state() -> Dict[str, Any]:
    _pg.reset_and_seed()
    _mongo.reset()
    return {"ok": True, "message": "Database & Mongo logs reset to 10 visits, 3 technicians, and 4 waitlist customers.", "state": _snapshot()}


@app.post("/api/call")
def simulate_call(req: SimulateCallRequest) -> Dict[str, Any]:
    visit = _pg.get_visit(req.visit_id)
    if not visit:
        raise HTTPException(status_code=404, detail=f"Visit '{req.visit_id}' not found")
    visit = dict(visit)
    if req.custom_appliance:
        visit["appliance"] = req.custom_appliance.strip()
    if req.custom_landmark:
        visit["landmark"] = req.custom_landmark.strip()

    try:
        state, trace = _graph.run_call(
            visit=visit,
            dtmf_digit=req.dtmf_digit,
            utterance=req.utterance,
            channel=req.channel,
            force_slot_full=req.force_slot_full,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    save_trace_json(trace, "interactive_trace.json")
    nodes_visited = [step["agent"] for step in state.get("decision_logs", [])]
    # Deduplicate preserving order
    ordered_nodes = list(dict.fromkeys(nodes_visited))
    return {
        "ok": True,
        "nodes_visited": ordered_nodes,
        "result": {
            "call_id": state.get("call_id"),
            "visit_id": state.get("visit_id"),
            "customer_name": state.get("customer_name"),
            "call_outcome": state.get("call_outcome"),
            "final_status": state.get("final_status"),
            "reply_message": state.get("reply_message"),
            "decision_reason": state.get("decision_reason"),
            "sent_to_human": bool(state.get("sent_to_human", False)),
            "human_priority": state.get("human_priority"),
            "human_reason": state.get("human_reason"),
            "do_not_call": bool(state.get("do_not_call", False)),
            "assigned_technician_name": state.get("assigned_technician_name"),
            "assigned_slot": state.get("assigned_slot"),
            "alternative_slots": state.get("alternative_slots", []),
            "waitlist_promoted": state.get("waitlist_promoted"),
            "extracted_details": state.get("extracted_details"),
            "rag_result": state.get("rag_result"),
            "transcript": state.get("transcript", []),
            "decision_logs": state.get("decision_logs", []),
        },
        "trace": trace,
        "state": _snapshot(),
    }


@app.post("/api/run-full-day")
def run_full_day() -> Dict[str, Any]:
    _pg.reset_and_seed()
    _mongo.reset()
    outcomes: List[Dict[str, Any]] = []
    for sc in FULL_DAY_SCENARIOS:
        visit = _pg.get_visit(sc["visit_id"])
        state, trace = _graph.run_call(
            visit=visit,
            dtmf_digit=sc["dtmf"],
            utterance=sc["utterance"],
            channel="full_day_demo",
        )
        if sc["visit_id"] == "V-001":
            save_trace_json(trace, "success_trace.json")
        outcomes.append({
            "visit_id": sc["visit_id"],
            "customer_name": state.get("customer_name"),
            "dtmf": sc["dtmf"],
            "utterance": sc["utterance"],
            "final_status": state.get("final_status"),
            "sent_to_human": bool(state.get("sent_to_human", False)),
            "human_priority": state.get("human_priority"),
            "decision_reason": state.get("decision_reason"),
        })
    return {"ok": True, "outcomes": outcomes, "state": _snapshot()}


@app.post("/api/test-double-booking")
def test_double_booking() -> Dict[str, Any]:
    vdate = tomorrow_iso()
    rows = _pg.get_schedule_by_technician(vdate)
    if not rows:
        # Run a single confirmation first so we have a real booked slot to collide with
        v = _pg.get_visit("V-001")
        _graph.run_call(visit=v, dtmf_digit="1", utterance="My AC is not cooling near Shiv Mandir 9 to 11 AM")
        rows = _pg.get_schedule_by_technician(vdate)

    first = rows[0]
    tech = next(t for t in _pg.get_technicians() if t["name"] == first["technician_name"])
    try:
        _pg.assign_schedule_slot(
            visit_date=first["visit_date"],
            slot_label=first["time_slot"],
            technician_id=tech["technician_id"],
            customer_id="C-002",
            visit_id="V-002",
            source_type="booked",
            decision_reason="Simulated race-condition duplicate booking attempt",
        )
        return {"blocked": False, "message": "WARNING: Duplicate booking was not blocked!"}
    except Exception as exc:
        is_unique = isinstance(exc, sqlite3.IntegrityError) or "unique" in str(exc).lower() or "duplicate" in str(exc).lower()
        return {
            "blocked": is_unique,
            "attempted": f"{first['technician_name']} ({tech['technician_id']}) | {first['visit_date']} | {first['time_slot']}",
            "db_error": str(exc),
            "constraint": "UNIQUE (technician_id, visit_date, slot_label)",
            "message": "PASSED — Database rejected duplicate booking atomically!",
        }


@app.post("/api/run-test-cases")
def run_all_eight_tests() -> Dict[str, Any]:
    import tempfile

    results: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        for idx, case in enumerate(EIGHT_TEST_CASES):
            pg_tmp = PostgresRepo(database_url="", sqlite_path=tmp_path / f"tc_{idx}.sqlite3")
            mg_tmp = MongoRepo(mongo_uri="", fallback_path=tmp_path / f"tc_{idx}.json")
            pg_tmp.reset_and_seed()
            mg_tmp.reset()
            g_tmp = VoiceAgentGraph(pg_tmp, mg_tmp)
            visit = pg_tmp.get_visit(case["visit_id"])
            state, trace = g_tmp.run_call(
                visit=visit,
                dtmf_digit=case["dtmf"],
                utterance=case["utterance"],
                channel="test_suite",
                force_slot_full=case["force_slot_full"],
                call_id=f"CALL-{case['case_id']}",
            )
            if case["case_id"] == "TC-1":
                save_trace_json(trace, "failed_trace.json")
            cust = pg_tmp.get_customer(case["customer_id"]) or {}
            results.append({
                "case_id": case["case_id"],
                "title": case["title"],
                "dtmf": case["dtmf"],
                "utterance": case["utterance"],
                "final_status": state.get("final_status"),
                "sent_to_human": bool(state.get("sent_to_human", False)),
                "human_priority": state.get("human_priority"),
                "do_not_call_db": bool(cust.get("do_not_call", False)),
                "reply_message": state.get("reply_message"),
                "decision_reason": state.get("decision_reason"),
                "expected": case["expected"],
                "nodes_visited": list(dict.fromkeys([s["agent"] for s in state.get("decision_logs", [])])),
                "extracted_json": state.get("extracted_details"),
                "alternative_slots": state.get("alternative_slots", []),
                "waitlist_promoted": state.get("waitlist_promoted"),
            })
            pg_tmp.close()
            mg_tmp.close()

    return {"ok": True, "count": len(results), "results": results, "state": _snapshot()}


@app.post("/api/rag")
def ask_rag(req: RAGQueryRequest) -> Dict[str, Any]:
    return _rag.answer(req.query).model_dump()


@app.get("/api/artifacts")
def get_artifacts() -> Dict[str, Any]:
    jsonl_path = DATA_DIR / "finetuning_samples.jsonl"
    jsonl_samples = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    faq_md = (DATA_DIR / "faq_and_prices.md").read_text(encoding="utf-8")
    success_trace = json.loads((TRACES_DIR / "success_trace.json").read_text(encoding="utf-8")) if (TRACES_DIR / "success_trace.json").exists() else None
    failed_trace = json.loads((TRACES_DIR / "failed_trace.json").read_text(encoding="utf-8")) if (TRACES_DIR / "failed_trace.json").exists() else None
    return {
        "jsonl_samples": jsonl_samples,
        "faq_md": faq_md,
        "success_trace": success_trace,
        "failed_trace": failed_trace,
    }


@app.get("/integration-design", response_class=FileResponse)
def integration_design_page() -> FileResponse:
    return FileResponse(str(DOCS_DIR / "integration_design.html"))


def _open_browser() -> None:
    webbrowser.open("http://127.0.0.1:8000")


if __name__ == "__main__":
    import uvicorn

    print("\n" + "=" * 64)
    print("  HomeCare Voice AI Agent — Interactive Control Center")
    print("  Open: http://127.0.0.1:8000")
    print(f"  Backends: DB={_pg.backend} | Docs={_mongo.backend} | LLM={_graph.extractor.mode}")
    print(f"  LangSmith Cloud Live Tracing: {_langsmith_live}")
    print("=" * 64 + "\n")
    threading.Timer(1.2, _open_browser).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
