"""LangGraph three-agent orchestration graph for the Voice AI Repair Agent.

Graph topology:
    calling_agent
      ├── (wrong_key / no_answer) ────────────────────────────► END (saved to PG + Mongo)
      ├── (do_not_call) ──────────────────────────────────────► END (DND flag set in PG + Mongo)
      └── (confirm / reschedule / follow-up utterance) ──► detail_agent
                                                             ├── (do_not_call) ─► END
                                                             ├── (urgent_safety) ► human_handoff ─► END
                                                             ├── (question) ────► rag_node
                                                             │                      ├── (found) ─► decision_agent ─► END
                                                             │                      └── (miss)  ─► human_handoff  ─► END
                                                             ├── (unclear) ─────► human_handoff ─► END
                                                             └── (confirm/cancel/reschedule) ─► decision_agent ─► END
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

from langgraph.graph import END, StateGraph

from data.mock_data import SLOTS
from src.db.mongo_repo import MongoRepo
from src.db.postgres_repo import PostgresRepo
from src.llm import DetailExtractor
from src.rag import RepairFAQRAG
from src.schemas import CallState
from src.tracing import build_trace_record

CALL_PROMPT_TEXT = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."


class VoiceAgentGraph:
    """Compiled LangGraph pipeline wired to PostgresRepo, MongoRepo, RAG, and DetailExtractor."""

    def __init__(self, pg_repo: PostgresRepo, mongo_repo: MongoRepo) -> None:
        self.pg = pg_repo
        self.mongo = mongo_repo
        self.rag = RepairFAQRAG()
        self.extractor = DetailExtractor()
        self.graph = self._build_graph()

    def _build_graph(self):
        workflow = StateGraph(CallState)
        workflow.add_node("calling_agent", self.calling_agent)
        workflow.add_node("detail_agent", self.detail_agent)
        workflow.add_node("rag_node", self.rag_node)
        workflow.add_node("decision_agent", self.decision_agent)
        workflow.add_node("human_handoff", self.human_handoff)

        workflow.set_entry_point("calling_agent")
        workflow.add_conditional_edges(
            "calling_agent",
            lambda s: s.get("route", "end"),
            {
                "detail_agent": "detail_agent",
                "end": END,
            },
        )
        workflow.add_conditional_edges(
            "detail_agent",
            lambda s: s.get("route", "decision_agent"),
            {
                "rag_node": "rag_node",
                "decision_agent": "decision_agent",
                "human_handoff": "human_handoff",
                "end": END,
            },
        )
        workflow.add_conditional_edges(
            "rag_node",
            lambda s: s.get("route", "human_handoff"),
            {
                "decision_agent": "decision_agent",
                "human_handoff": "human_handoff",
            },
        )
        workflow.add_edge("decision_agent", END)
        workflow.add_edge("human_handoff", END)
        return workflow.compile()

    # ------------------------------------------------------------------
    # Node 1: Calling Agent
    # ------------------------------------------------------------------
    def calling_agent(self, state: CallState) -> Dict[str, Any]:
        dtmf = str(state.get("dtmf_digit", "")).strip().upper()
        utterance = (state.get("utterance") or "").strip()
        transcript: List[Dict[str, str]] = [
            {"role": "agent", "text": CALL_PROMPT_TEXT},
        ]
        logs: List[Dict[str, str]] = list(state.get("decision_logs") or [])

        # Respect prior DND flag
        customer = self.pg.get_customer(state["customer_id"])
        if customer and bool(customer.get("do_not_call")):
            reply = "Customer is on the Do Not Call list. Call skipped."
            logs.append({"agent": "calling_agent", "action": "skip_dnd", "reason": "Customer previously opted out (do_not_call=TRUE)."})
            return {
                "call_outcome": "do_not_call",
                "reply_message": reply,
                "transcript": transcript,
                "decision_logs": logs,
                "do_not_call": True,
                "final_status": "do_not_call",
                "decision_reason": "Skipped call because customer is marked Do Not Call.",
                "route": "end",
            }

        if dtmf == "NO_ANSWER" or dtmf == "":
            transcript.append({"role": "system", "text": "No answer / ring timeout."})
            reply = "Sorry we missed you. We will retry calling once more before confirming tomorrow's slot."
            logs.append({"agent": "calling_agent", "action": "no_answer", "reason": "No answer; retry scheduled and slot marked provisional."})
            return {
                "call_outcome": "no_answer",
                "reply_message": reply,
                "transcript": transcript,
                "decision_logs": logs,
                "final_status": "no_answer",
                "decision_reason": "No answer recorded; queued retry callback and kept slot provisional.",
                "route": "end",
            }

        transcript.append({"role": "customer", "text": f"[DTMF] {dtmf}"})

        if dtmf == "1":
            reply = "Thank you for confirming! Please tell us the appliance problem, address landmark, and preferred time slot."
            logs.append({"agent": "calling_agent", "action": "dtmf_confirm", "reason": "Customer pressed 1 to confirm."})
            return {
                "call_outcome": "confirmed",
                "reply_message": reply,
                "transcript": transcript,
                "decision_logs": logs,
                "route": "detail_agent",
            }

        if dtmf == "2":
            # Still inspect utterance if present (e.g., Case 8: "Do not call me again")
            reply = "Understood, we have noted your request to cancel tomorrow's visit."
            logs.append({"agent": "calling_agent", "action": "dtmf_cancel", "reason": "Customer pressed 2 to cancel."})
            return {
                "call_outcome": "cancelled",
                "reply_message": reply,
                "transcript": transcript,
                "decision_logs": logs,
                "route": "detail_agent",
            }

        if dtmf == "3":
            reply = "Sure, let's reschedule. Please share the appliance problem, address landmark, and preferred time slot."
            logs.append({"agent": "calling_agent", "action": "dtmf_reschedule", "reason": "Customer pressed 3 to reschedule."})
            return {
                "call_outcome": "reschedule_requested",
                "reply_message": reply,
                "transcript": transcript,
                "decision_logs": logs,
                "route": "detail_agent",
            }

        # Wrong key (e.g., Case 1: presses 7)
        reply = f"Sorry, '{dtmf}' is not a valid option. Please press 1 to confirm, 2 to cancel, or 3 to reschedule."
        logs.append({"agent": "calling_agent", "action": "wrong_key", "reason": f"Invalid DTMF key '{dtmf}'; saved and marked for retry."})
        return {
            "call_outcome": "wrong_key",
            "reply_message": reply,
            "transcript": transcript,
            "decision_logs": logs,
            "final_status": "wrong_key",
            "decision_reason": f"Invalid DTMF key '{dtmf}' pressed; logged response and scheduled retry.",
            "route": "end",
        }

    # ------------------------------------------------------------------
    # Node 2: Detail Agent (LangChain structured output: Hindi / English)
    # ------------------------------------------------------------------
    def detail_agent(self, state: CallState) -> Dict[str, Any]:
        utterance = (state.get("utterance") or "").strip()
        transcript = list(state.get("transcript") or [])
        logs = list(state.get("decision_logs") or [])
        transcript.append({"role": "agent", "text": state.get("reply_message", "")})

        if not utterance:
            # DTMF 2 with no extra text -> clean cancellation
            if state.get("call_outcome") == "cancelled":
                details = {
                    "appliance": state.get("appliance"),
                    "problem_summary": "Cancelled via DTMF",
                    "address_landmark": state.get("landmark"),
                    "preferred_slot": None,
                    "language": state.get("language_pref", "en"),
                    "intent_update": "cancel",
                    "is_urgent": False,
                    "needs_human": False,
                    "confidence": 0.99,
                }
                logs.append({"agent": "detail_agent", "action": "no_text_cancel", "reason": "Confirmed cancellation from DTMF 2."})
                return {
                    "transcript": transcript,
                    "extracted_details": details,
                    "decision_logs": logs,
                    "route": "decision_agent",
                }
            # Confirmed/rescheduled without details -> ask human or keep original
            details = {
                "appliance": state.get("appliance"),
                "problem_summary": "No follow-up detail provided",
                "address_landmark": state.get("landmark"),
                "preferred_slot": state.get("original_slot"),
                "language": state.get("language_pref", "en"),
                "intent_update": "confirm",
                "is_urgent": False,
                "needs_human": False,
                "confidence": 0.85,
            }
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "route": "decision_agent",
            }

        transcript.append({"role": "customer", "text": utterance})
        parsed = self.extractor.extract(
            utterance=utterance,
            appliance=state.get("appliance"),
            landmark=state.get("landmark"),
            dtmf_digit=state.get("dtmf_digit", "1"),
        )
        details = parsed.model_dump()
        logs.append({
            "agent": "detail_agent",
            "action": f"extracted_{parsed.intent_update}",
            "reason": f"Parsed via {self.extractor.mode} (lang={parsed.language}, slot={parsed.preferred_slot}).",
        })

        # Case 8: Do Not Call
        if parsed.intent_update == "do_not_call":
            self.pg.mark_do_not_call(state["customer_id"])
            reply = "We respect your preference. You have been added to our Do Not Call list and will not receive further calls."
            logs.append({"agent": "detail_agent", "action": "set_dnd", "reason": "Customer requested Do Not Call; updated DB flag do_not_call=TRUE."})
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "call_outcome": "do_not_call",
                "reply_message": reply,
                "do_not_call": True,
                "final_status": "do_not_call",
                "decision_reason": "Customer opted out ('Do not call me again'); DND flag saved and retries stopped.",
                "route": "end",
            }

        # Case 6: Urgent safety hazard (burning smell, smoke, sparks, etc.)
        if parsed.is_urgent or parsed.intent_update == "urgent_safety":
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "is_urgent": True,
                "needs_human": True,
                "call_outcome": "urgent_human",
                "human_priority": "URGENT",
                "human_reason": f"Safety hazard reported: {parsed.problem_summary}.",
                "reply_message": (
                    "SAFETY ALERT: Please turn off the main power switch and unplug the appliance immediately if it is safe to do so. "
                    "Do not use it. A human safety specialist is calling you back urgently."
                ),
                "route": "human_handoff",
            }

        # Case 7: Question routed to FAQ/Price-list RAG
        if parsed.intent_update == "question":
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "route": "rag_node",
            }

        # Case 4: Unclear/vague slot -> human handoff
        if parsed.intent_update == "unclear":
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "needs_human": True,
                "call_outcome": "needs_human",
                "human_priority": "NORMAL",
                "human_reason": f"Unclear time slot from customer reply: '{utterance}'.",
                "reply_message": "I want to make sure we pick the exact right time for you. Passing your booking to a human coordinator to confirm.",
                "route": "human_handoff",
            }

        # Case 3: Pressed 1, then said "Actually, I will not be home" -> cancel!
        if parsed.intent_update == "cancel":
            logs.append({"agent": "detail_agent", "action": "intent_flip_cancel", "reason": "Customer changed mind after initial DTMF choice; cancelling visit."})
            return {
                "transcript": transcript,
                "extracted_details": details,
                "decision_logs": logs,
                "call_outcome": "cancelled",
                "reply_message": "No problem, I have cancelled tomorrow's visit and freed the slot for another customer.",
                "route": "decision_agent",
            }

        return {
            "transcript": transcript,
            "extracted_details": details,
            "decision_logs": logs,
            "route": "decision_agent",
        }

    # ------------------------------------------------------------------
    # RAG Node: FAQ & Standard Price List
    # ------------------------------------------------------------------
    def rag_node(self, state: CallState) -> Dict[str, Any]:
        utterance = state.get("utterance", "")
        logs = list(state.get("decision_logs") or [])
        rag_ans = self.rag.answer(utterance)
        rag_dict = rag_ans.model_dump()

        if rag_ans.found:
            logs.append({"agent": "rag_node", "action": "rag_hit", "reason": f"Answered from FAQ section '{rag_ans.matched_section}' (score={rag_ans.score})."})
            return {
                "rag_result": rag_dict,
                "reply_message": rag_ans.answer,
                "decision_logs": logs,
                "route": "decision_agent",
            }

        logs.append({"agent": "rag_node", "action": "rag_miss", "reason": f"Answer not found in FAQ/price list (score={rag_ans.score}); escalating to human."})
        return {
            "rag_result": rag_dict,
            "reply_message": rag_ans.answer,
            "decision_logs": logs,
            "needs_human": True,
            "call_outcome": "needs_human",
            "human_priority": "NORMAL",
            "human_reason": f"RAG miss: FAQ does not contain an answer for '{utterance}'.",
            "route": "human_handoff",
        }

    # ------------------------------------------------------------------
    # Node 3: Decision Agent (Assign Technician / Fill Freed Slot)
    # ------------------------------------------------------------------
    def _find_available_tech(self, visit_date: str, slot_label: str) -> Optional[Dict[str, Any]]:
        booked_ids = set(self.pg.get_booked_tech_ids_for_slot(visit_date, slot_label))
        for tech in self.pg.get_technicians():
            if tech["technician_id"] not in booked_ids:
                return tech
        return None

    def _find_alternative_slots(self, visit_date: str, exclude_slot: str) -> List[str]:
        alts = []
        for slot in SLOTS:
            if slot == exclude_slot:
                continue
            if self._find_available_tech(visit_date, slot) is not None:
                alts.append(slot)
        return alts

    def _try_promote_waitlist(self, visit_date: str, freed_slot: str) -> Optional[Dict[str, Any]]:
        tech = self._find_available_tech(visit_date, freed_slot)
        if tech is None:
            return None
        waiting = self.pg.get_waiting_list(status="waiting")
        # Prefer exact slot match by priority, otherwise highest-priority waiting customer
        match = next((w for w in waiting if w["preferred_slot"] == freed_slot), None)
        if match is None and waiting:
            match = waiting[0]
        if match is None:
            return None
        new_visit_id = f"V-WL-{match['waitlist_id']}"
        reason = f"Promoted waitlist {match['waitlist_id']} ({match['customer_name']}) into freed slot {freed_slot}."
        self.pg.mark_waitlist_assigned(match["waitlist_id"], new_visit_id, visit_date, freed_slot, match)
        self.pg.assign_schedule_slot(
            visit_date=visit_date,
            slot_label=freed_slot,
            technician_id=tech["technician_id"],
            customer_id=match["customer_id"],
            visit_id=new_visit_id,
            source_type="waitlist",
            decision_reason=reason,
        )
        return {
            "waitlist_id": match["waitlist_id"],
            "customer_name": match["customer_name"],
            "technician_name": tech["name"],
            "slot": freed_slot,
            "reason": reason,
        }

    def decision_agent(self, state: CallState) -> Dict[str, Any]:
        details = state.get("extracted_details") or {}
        intent = details.get("intent_update", "confirm")
        logs = list(state.get("decision_logs") or [])
        visit_date = state["visit_date"]
        orig_slot = state["original_slot"]
        target_slot = details.get("preferred_slot") or orig_slot

        # Handle Cancellation (DTMF 2 or Case 3 intent flip)
        if intent == "cancel" or state.get("call_outcome") == "cancelled":
            promoted = self._try_promote_waitlist(visit_date, orig_slot)
            reason = f"Visit cancelled; freed slot {orig_slot}" + (
                f" and assigned to waitlist {promoted['waitlist_id']} ({promoted['customer_name']})."
                if promoted
                else " (no waiting-list customer needed this slot)."
            )
            logs.append({"agent": "decision_agent", "action": "cancel_and_backfill", "reason": reason})
            return {
                "final_status": "cancelled",
                "decision_reason": reason,
                "waitlist_promoted": promoted,
                "decision_logs": logs,
                "call_outcome": "cancelled",
            }

        # Case 5: Requested slot is already full (forced in test or real DB capacity check)
        force_full = state.get("force_slot_full")
        tech = None if (force_full and target_slot == force_full) else self._find_available_tech(visit_date, target_slot)
        if tech is None:
            alt_slots = [s for s in self._find_alternative_slots(visit_date, target_slot) if s != force_full]
            if alt_slots:
                reply = f"Slot {target_slot} is already full. The nearest open slots are {', '.join(alt_slots[:2])}. I have logged this for confirmation."
            else:
                reply = f"Slot {target_slot} is already full and no other slots are open tomorrow. Passing to a human agent."
            reason = f"Requested slot {target_slot} is full; avoided double-booking and offered alternatives {alt_slots[:2]}."
            logs.append({"agent": "decision_agent", "action": "slot_full", "reason": reason})
            return {
                "call_outcome": "slot_full",
                "reply_message": reply,
                "alternative_slots": alt_slots,
                "sent_to_human": True,
                "human_priority": "NORMAL",
                "human_reason": reason,
                "final_status": "needs_human",
                "decision_reason": reason,
                "decision_logs": logs,
            }

        source_type = "rescheduled" if intent == "reschedule" or target_slot != orig_slot else "booked"
        final_status = "rescheduled" if source_type == "rescheduled" else "confirmed"
        no_new_slot_note = " — no new slot specified, kept original slot" if intent == "reschedule" and details.get("preferred_slot") is None else ""
        reason = f"Assigned {tech['name']} ({tech['technician_id']}) to {target_slot} ({final_status}{no_new_slot_note})."
        self.pg.assign_schedule_slot(
            visit_date=visit_date,
            slot_label=target_slot,
            technician_id=tech["technician_id"],
            customer_id=state["customer_id"],
            visit_id=state["visit_id"],
            source_type=source_type,
            decision_reason=reason,
        )
        # If customer moved out of their original slot, free it for the waitlist
        promoted = self._try_promote_waitlist(visit_date, orig_slot) if target_slot != orig_slot else None
        logs.append({"agent": "decision_agent", "action": "assigned_slot", "reason": reason})
        app_name = details.get("appliance") or state.get("appliance") or "appliance"
        prob = details.get("problem_summary") or "scheduled repair"
        lm = details.get("address_landmark") or state.get("landmark") or "your address"
        reply = (
            f"All set! Technician {tech['name']} is {final_status} for tomorrow during {target_slot} "
            f"for your {app_name} ({prob}) at {lm}."
        )
        return {
            "assigned_technician_id": tech["technician_id"],
            "assigned_technician_name": tech["name"],
            "assigned_slot": target_slot,
            "waitlist_promoted": promoted,
            "final_status": final_status,
            "decision_reason": reason,
            "reply_message": reply,
            "decision_logs": logs,
        }

    # ------------------------------------------------------------------
    # Human Handoff Node (Urgent safety, Vague slot, RAG miss)
    # ------------------------------------------------------------------
    def human_handoff(self, state: CallState) -> Dict[str, Any]:
        priority = state.get("human_priority") or "NORMAL"
        reason = state.get("human_reason") or "Requires manual human review."
        status = "urgent_human" if priority == "URGENT" else "needs_human"
        logs = list(state.get("decision_logs") or [])
        logs.append({"agent": "human_handoff", "action": f"escalate_{priority.lower()}", "reason": reason})
        return {
            "sent_to_human": True,
            "human_priority": priority,
            "human_reason": reason,
            "final_status": status,
            "decision_reason": f"Escalated to human ({priority}): {reason}",
            "decision_logs": logs,
        }

    # ------------------------------------------------------------------
    # Run & Persist one call
    # ------------------------------------------------------------------
    def run_call(
        self,
        visit: Dict[str, Any],
        dtmf_digit: str,
        utterance: str = "",
        channel: str = "voice_sim",
        force_slot_full: Optional[str] = None,
        call_id: Optional[str] = None,
    ) -> tuple[CallState, Dict[str, Any]]:
        t0 = time.perf_counter()
        cid = call_id or f"CALL-{uuid.uuid4().hex[:6].upper()}"
        customer = self.pg.get_customer(visit["customer_id"]) or {}

        initial_state: CallState = {
            "call_id": cid,
            "visit_id": visit["visit_id"],
            "customer_id": visit["customer_id"],
            "customer_name": customer.get("full_name", visit["customer_id"]),
            "visit_date": visit["visit_date"],
            "original_slot": visit["original_slot"],
            "appliance": visit["appliance"],
            "landmark": visit.get("landmark") or "",
            "language_pref": customer.get("language_pref", "en"),
            "channel": channel,
            "dtmf_digit": dtmf_digit,
            "utterance": utterance,
            "force_slot_full": force_slot_full,
            "decision_logs": [],
            "sent_to_human": False,
            "do_not_call": False,
            "alternative_slots": [],
        }

        result: CallState = self.graph.invoke(initial_state)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # Persist to PostgreSQL (or SQLite fallback)
        details = result.get("extracted_details") or {}
        self.pg.save_call_response(
            visit_id=visit["visit_id"],
            customer_id=visit["customer_id"],
            dtmf_digit=dtmf_digit,
            call_outcome=result.get("call_outcome", "needs_human"),
            reply_message=result.get("reply_message", ""),
            raw_transcript=utterance,
            call_sid=cid,
        )
        self.pg.update_visit_status(
            visit_id=visit["visit_id"],
            status=result.get("final_status", "needs_human"),
            problem_notes=details.get("problem_summary"),
            landmark=details.get("address_landmark"),
            requested_slot=details.get("preferred_slot") or result.get("assigned_slot"),
        )

        # Persist to MongoDB (or JSON fallback)
        mongo_doc = {
            "call_id": cid,
            "visit_id": visit["visit_id"],
            "customer_id": visit["customer_id"],
            "customer_name": result.get("customer_name"),
            "channel": channel,
            "dtmf_digit": dtmf_digit,
            "language": details.get("language", customer.get("language_pref", "en")),
            "transcript": result.get("transcript", []),
            "extracted_json": details or None,
            "rag_interaction": result.get("rag_result"),
            "decision_logs": result.get("decision_logs", []),
            "sent_to_human": bool(result.get("sent_to_human", False)),
            "human_priority": result.get("human_priority"),
            "human_reason": result.get("human_reason"),
            "final_status": result.get("final_status"),
            "decision_reason": result.get("decision_reason"),
            "reply_message": result.get("reply_message"),
        }
        self.mongo.save_call_log(mongo_doc)

        # Build LangSmith-format trace record
        is_failed = result.get("final_status") in ("wrong_key", "no_answer", "needs_human", "urgent_human")
        child_runs = [
            {
                "name": step["agent"],
                "run_type": "chain",
                "action": step["action"],
                "reason": step["reason"],
            }
            for step in result.get("decision_logs", [])
        ]
        trace = build_trace_record(
            name=f"voice_agent_call:{visit['visit_id']}",
            run_type="chain",
            inputs={"visit_id": visit["visit_id"], "dtmf": dtmf_digit, "utterance": utterance},
            outputs={
                "final_status": result.get("final_status"),
                "assigned_technician": result.get("assigned_technician_name"),
                "assigned_slot": result.get("assigned_slot"),
                "sent_to_human": result.get("sent_to_human"),
                "decision_reason": result.get("decision_reason"),
            },
            child_runs=child_runs,
            status="error" if is_failed and result.get("final_status") in ("wrong_key", "no_answer") else "success",
            error=result.get("decision_reason") if is_failed and result.get("final_status") in ("wrong_key", "no_answer") else None,
            duration_ms=elapsed_ms,
        )
        return result, trace
