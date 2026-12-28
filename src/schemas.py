"""Pydantic schemas and LangGraph state definitions."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class RepairDetails(BaseModel):
    """Structured JSON extracted from Hindi, Hinglish, or English customer replies."""

    appliance: Optional[str] = Field(
        default=None,
        description="Home appliance name (e.g., AC, washing machine, refrigerator, microwave, geyser, water purifier).",
    )
    problem_summary: Optional[str] = Field(
        default=None,
        description="Concise English summary of the appliance issue.",
    )
    address_landmark: Optional[str] = Field(
        default=None,
        description="Nearby landmark mentioned by the customer.",
    )
    preferred_slot: Optional[Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]] = Field(
        default=None,
        description="Normalized 2-hour slot if explicitly provided, else null.",
    )
    language: Literal["en", "hi"] = Field(
        default="en",
        description="Detected customer language ('hi' for Hindi/Hinglish, 'en' for English).",
    )
    intent_update: Literal[
        "confirm", "cancel", "reschedule", "unclear", "urgent_safety", "question", "do_not_call"
    ] = Field(
        default="confirm",
        description="Latest customer intent extracted from the utterance.",
    )
    is_urgent: bool = Field(
        default=False,
        description="True if customer reports burning smell, smoke, sparks, shock, or gas leak.",
    )
    needs_human: bool = Field(
        default=False,
        description="True if request is vague, urgent, or cannot be resolved automatically.",
    )
    confidence: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description="Extraction confidence score between 0 and 1.",
    )


class RAGAnswer(BaseModel):
    """Result from the FAQ & price-list RAG retriever."""

    query: str
    found: bool
    answer: str
    matched_section: Optional[str] = None
    score: float = 0.0
    needs_human: bool = False


class CallState(TypedDict, total=False):
    """Shared LangGraph state passed across Calling, Detail, RAG, Decision, and Handoff nodes."""

    call_id: str
    visit_id: str
    customer_id: str
    customer_name: str
    visit_date: str
    original_slot: str
    appliance: str
    landmark: str
    language_pref: str
    channel: str

    # Inputs
    dtmf_digit: str
    utterance: str
    force_slot_full: Optional[str]

    # Intermediate outputs
    call_outcome: str
    reply_message: str
    transcript: List[Dict[str, str]]
    extracted_details: Dict[str, Any]
    rag_result: Optional[Dict[str, Any]]
    decision_logs: List[Dict[str, str]]

    # Routing & escalation flags
    route: str
    is_urgent: bool
    needs_human: bool
    sent_to_human: bool
    human_priority: Optional[str]
    human_reason: Optional[str]
    do_not_call: bool

    # Scheduling result
    assigned_technician_id: Optional[str]
    assigned_technician_name: Optional[str]
    assigned_slot: Optional[str]
    waitlist_promoted: Optional[Dict[str, Any]]
    alternative_slots: List[str]
    final_status: str
    decision_reason: str
