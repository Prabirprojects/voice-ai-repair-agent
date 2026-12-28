// =============================================================================
// MongoDB Demo Queries - Home Appliance Repair Voice AI Agent
// Database: repair_agent | Collection: call_logs
// =============================================================================

// 1. Insert / Example document structure (stored automatically by MongoRepo)
/*
{
  "call_id": "CALL-TC06",
  "visit_id": "V-006",
  "customer_id": "C-006",
  "customer_name": "Neha Kapoor",
  "timestamp": "2026-12-28T09:05:12Z",
  "channel": "voice_sim",
  "dtmf_digit": "1",
  "language": "en",
  "transcript": [
    {"role": "agent", "text": "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."},
    {"role": "customer", "text": "1"},
    {"role": "customer", "text": "There is a burning smell coming from my microwave near Metro Gate 2."}
  ],
  "extracted_json": {
    "appliance": "microwave",
    "problem_summary": "Burning smell coming from the appliance",
    "address_landmark": "Metro Gate 2",
    "preferred_slot": null,
    "language": "en",
    "intent_update": "urgent_safety",
    "is_urgent": true,
    "needs_human": true,
    "confidence": 0.98
  },
  "rag_interaction": null,
  "decision_logs": [
    {"agent": "calling_agent", "action": "dtmf_confirm", "reason": "Customer pressed 1 to confirm."},
    {"agent": "detail_agent", "action": "safety_flag", "reason": "Detected urgent hazard keyword: burning smell."},
    {"agent": "human_handoff", "action": "escalate_urgent", "reason": "URGENT safety risk — burning smell requires immediate human callback and safety advice."}
  ],
  "sent_to_human": true,
  "human_priority": "URGENT",
  "human_reason": "Customer reported a burning smell from the microwave.",
  "final_status": "urgent_human"
}
*/

// 2. DEMO QUERY: Find all cases sent to a human (urgent first, newest first)
db.call_logs.find(
  { sent_to_human: true },
  {
    _id: 0,
    call_id: 1,
    visit_id: 1,
    customer_name: 1,
    human_priority: 1,
    human_reason: 1,
    final_status: 1,
    "extracted_json.appliance": 1,
    "extracted_json.problem_summary": 1,
    timestamp: 1
  }
).sort({ human_priority: -1, timestamp: -1 });
