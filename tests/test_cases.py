"""Automated verification suite for all 8 required test cases, RAG, DB constraints, and JSONL samples."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from data.mock_data import EIGHT_TEST_CASES
from src.config import DATA_DIR
from src.db.mongo_repo import MongoRepo
from src.db.postgres_repo import PostgresRepo
from src.graph import VoiceAgentGraph
from src.rag import RepairFAQRAG


@pytest.fixture
def env(tmp_path: Path):
    pg = PostgresRepo(database_url="", sqlite_path=tmp_path / "test.sqlite3")
    mongo = MongoRepo(mongo_uri="", fallback_path=tmp_path / "mongo.json")
    pg.reset_and_seed()
    mongo.reset()
    graph = VoiceAgentGraph(pg, mongo)
    yield pg, mongo, graph
    pg.close()
    mongo.close()


def _case(cid: str):
    return next(c for c in EIGHT_TEST_CASES if c["case_id"] == cid)


def test_case_1_wrong_key(env):
    pg, mongo, graph = env
    c = _case("TC-1")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["final_status"] == "wrong_key"
    assert state["call_outcome"] == "wrong_key"
    assert "not a valid option" in state["reply_message"].lower()


def test_case_2_no_answer(env):
    pg, mongo, graph = env
    c = _case("TC-2")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["final_status"] == "no_answer"
    assert state["call_outcome"] == "no_answer"


def test_case_3_confirm_then_cancel(env):
    pg, mongo, graph = env
    c = _case("TC-3")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["final_status"] == "cancelled"
    assert state["waitlist_promoted"] is not None
    assert state["waitlist_promoted"]["slot"] == "09:00-11:00"


def test_case_4_vague_after_lunch(env):
    pg, mongo, graph = env
    c = _case("TC-4")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["sent_to_human"] is True
    assert state["final_status"] == "needs_human"
    assert state["extracted_details"]["preferred_slot"] is None


def test_case_5_slot_already_full(env):
    pg, mongo, graph = env
    c = _case("TC-5")
    state, _ = graph.run_call(
        pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"], force_slot_full=c["force_slot_full"]
    )
    assert state["call_outcome"] == "slot_full"
    assert state["sent_to_human"] is True
    assert len(state["alternative_slots"]) >= 1


def test_case_6_burning_smell_urgent(env):
    pg, mongo, graph = env
    c = _case("TC-6")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["final_status"] == "urgent_human"
    assert state["human_priority"] == "URGENT"
    assert state["sent_to_human"] is True
    assert "safety" in state["reply_message"].lower()


def test_case_7_unknown_repair_cost_rag_miss(env):
    pg, mongo, graph = env
    c = _case("TC-7")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["rag_result"]["found"] is False
    assert state["sent_to_human"] is True
    assert state["final_status"] == "needs_human"
    assert "do not have the exact repair cost" in state["reply_message"].lower()


def test_case_8_do_not_call(env):
    pg, mongo, graph = env
    c = _case("TC-8")
    state, _ = graph.run_call(pg.get_visit(c["visit_id"]), c["dtmf"], c["utterance"])
    assert state["final_status"] == "do_not_call"
    customer = pg.get_customer(c["customer_id"])
    assert bool(customer["do_not_call"]) is True


def test_rag_known_faq_hit():
    rag = RepairFAQRAG()
    ans = rag.answer("What is the inspection fee?")
    assert ans.found is True
    assert "299" in ans.answer
    assert ans.needs_human is False


def test_double_booking_prevented(env):
    pg, _, _ = env
    v = pg.get_visit("V-001")
    pg.assign_schedule_slot(v["visit_date"], "09:00-11:00", "T-1", "C-001", "V-001", "booked", "First booking")
    with pytest.raises(sqlite3.IntegrityError):
        pg.assign_schedule_slot(v["visit_date"], "09:00-11:00", "T-1", "C-002", "V-002", "booked", "Duplicate booking")


def test_jsonl_samples_valid():
    path = DATA_DIR / "finetuning_samples.jsonl"
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 10
    required_keys = {
        "appliance", "problem_summary", "address_landmark", "preferred_slot",
        "language", "intent_update", "is_urgent", "needs_human", "confidence",
    }
    langs = set()
    for line in lines:
        obj = json.loads(line)
        assert len(obj["messages"]) == 3
        payload = json.loads(obj["messages"][2]["content"])
        assert set(payload.keys()) == required_keys
        langs.add(payload["language"])
    assert langs == {"en", "hi"}
