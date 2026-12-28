# Tomorrow's Technician Schedule & Database Demo Output

- **Visit Date:** `2026-12-29`
- **Relational Backend:** `sqlite_fallback` (enforces `UNIQUE(technician_id, visit_date, slot_label)`)
- **Document Backend:** `json_fallback`
- **Double-Booking Constraint Test:** `PASSED — duplicate slot rejected by DB`

## SQL Query Output: Tomorrow's Schedule by Technician

| Technician | Specialty | Time Slot | Customer | Appliance | Landmark | Source | One-Line Reason |
|---|---|---|---|---|---|---|---|
| Amit Patel | Microwave, Geyser & Multi | `09:00-11:00` | Manish Tiwari | AC | Near Subhash Nagar Metro | `waitlist` | Promoted waitlist W-001 (Manish Tiwari) into freed slot 09:00-11:00. |
| Ravi Sharma | AC & Cooling | `09:00-11:00` | Aarav Mehta | AC | Shiv Mandir ke paas | `booked` | Assigned Ravi Sharma (T-1) to 09:00-11:00 (confirmed). |
| Ravi Sharma | AC & Cooling | `11:00-13:00` | Sunita Devi | AC | Near Lajpat Nagar Metro | `booked` | Assigned Ravi Sharma (T-1) to 11:00-13:00 (confirmed). |
| Ravi Sharma | AC & Cooling | `16:00-18:00` | Deepak Joshi | water purifier | Mother Dairy ke piche | `rescheduled` | Assigned Ravi Sharma (T-1) to 16:00-18:00 (rescheduled). |
| Suresh Verma | Washing Machine & Fridge | `09:00-11:00` | Priya Nair | washing machine | Opposite Apollo Pharmacy | `booked` | Assigned Suresh Verma (T-2) to 09:00-11:00 (confirmed). |
| Suresh Verma | Washing Machine & Fridge | `11:00-13:00` | Pooja Mishra | refrigerator | Near West Patel Market | `waitlist` | Promoted waitlist W-004 (Pooja Mishra) into freed slot 11:00-13:00. |

## MongoDB Query Output: Cases Sent to a Human (`db.call_logs.find({ sent_to_human: true })`)

| Call ID | Visit | Customer | Priority | Status | Reason |
|---|---|---|---|---|---|
| `CALL-E6E8F7` | `V-006` | Neha Kapoor | **URGENT** | `urgent_human` | Safety hazard reported: Burning smell from appliance. |
| `CALL-10A807` | `V-007` | Karan Malhotra | **NORMAL** | `needs_human` | RAG miss: FAQ does not contain an answer for 'How much will the repair cost for my fridge PCB?'. |
| `CALL-127E60` | `V-008` | Meera Iyer | **NORMAL** | `needs_human` | Unclear time slot from customer reply: 'Come sometime after lunch, maybe. Near SBI ATM, my geyser heats slowly.'. |

## One Saved MongoDB Document (Sample)

```json
{
  "call_id": "CALL-E6E8F7",
  "visit_id": "V-006",
  "customer_id": "C-006",
  "customer_name": "Neha Kapoor",
  "channel": "voice_sim",
  "dtmf_digit": "1",
  "language": "en",
  "transcript": [
    {
      "role": "agent",
      "text": "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
    },
    {
      "role": "customer",
      "text": "[DTMF] 1"
    },
    {
      "role": "agent",
      "text": "Thank you for confirming! Please tell us the appliance problem, address landmark, and preferred time slot."
    },
    {
      "role": "customer",
      "text": "There is a burning smell coming from my microwave near Metro Gate 2."
    }
  ],
  "extracted_json": {
    "appliance": "microwave",
    "problem_summary": "Burning smell from appliance",
    "address_landmark": "Near Metro Gate 2",
    "preferred_slot": null,
    "language": "en",
    "intent_update": "urgent_safety",
    "is_urgent": true,
    "needs_human": true,
    "confidence": 0.99
  },
  "rag_interaction": null,
  "decision_logs": [
    {
      "agent": "calling_agent",
      "action": "dtmf_confirm",
      "reason": "Customer pressed 1 to confirm."
    },
    {
      "agent": "detail_agent",
      "action": "extracted_urgent_safety",
      "reason": "Parsed via llm (lang=en, slot=None)."
    },
    {
      "agent": "human_handoff",
      "action": "escalate_urgent",
      "reason": "Safety hazard reported: Burning smell from appliance."
    }
  ],
  "sent_to_human": true,
  "human_priority": "URGENT",
  "human_reason": "Safety hazard reported: Burning smell from appliance.",
  "final_status": "urgent_human",
  "decision_reason": "Escalated to human (URGENT): Safety hazard reported: Burning smell from appliance.",
  "reply_message": "SAFETY ALERT: Please turn off the main power switch and unplug the appliance immediately if it is safe to do so. Do not use it. A human safety specialist is calling you back urgently.",
  "timestamp": "2026-12-28T09:54:14.395590+00:00"
}
```
