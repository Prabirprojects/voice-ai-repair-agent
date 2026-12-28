# One-Page Integration Design: Voice AI Agent ↔ Existing Booking Platform

> No-code architecture showing APIs, webhooks, database tables, and failure handling.

```mermaid
flowchart LR
    BP["Existing Booking Platform\n(CRM + Scheduler UI)"]
    ORCH["Confirmation Orchestrator\n(Cron / Queue Worker)"]
    TEL["Telephony Provider\n(Twilio / Exotel)"]
    AI["Voice AI Service\n(LangGraph + LangChain + RAG)"]
    PG[("PostgreSQL\nSystem of Record")]
    MG[("MongoDB\nTranscripts & Logs")]
    LS["LangSmith\nTracing & Alerts"]
    HQ["Human Support Queue\n(Dashboard / Slack / Ticket)"]
    DLQ["Dead-Letter Queue\n(Failed Jobs / Manual Review)"]

    BP -->|"1. GET /bookings/tomorrow\n(T-1 day 6:00 PM)"| ORCH
    ORCH -->|"2. POST /calls/outbound\n(consent & DND check)"| TEL
    TEL <-->|"3. Webhooks:\n/twilio/answer, /dtmf, /details"| AI
    AI <-->|"Read/Write visits, schedule,\nDND, waitlist (idempotent)"| PG
    AI -->|"Write transcripts, JSON,\ndecision logs"| MG
    AI -->|"Run traces & errors"| LS
    AI -->|"4. Webhook:\nPOST /booking-platform/events"| BP
    AI -->|"5. Urgent / Unclear / RAG Miss"| HQ
    ORCH -->|"After max retries"| DLQ
    TEL -.->|"Call failed / 5xx"| DLQ
```

## 1. APIs Exposed & Consumed
| Direction | Endpoint | Purpose | Auth / Safeguard |
|---|---|---|---|
| Platform → AI | `POST /api/v1/campaigns/confirm-tomorrow` | Triggers tomorrow's confirmation batch (idempotent by `visit_date` + `campaign_id`). | Bearer JWT / mTLS |
| AI → Platform | `GET /bookings?date=YYYY-MM-DD&status=scheduled` | Fetches tomorrow's booked visits and waiting-list customers. | API Key + Read scope |
| AI → Platform | `POST /webhooks/booking-events` | Pushes `CONFIRMED`, `CANCELLED`, `RESCHEDULED`, `WAITLIST_PROMOTED`, `DND_OPT_OUT`. | HMAC-SHA256 signature |
| AI → Support | `POST /api/v1/tickets/escalate` | Creates `URGENT` (burning smell/safety) or `NORMAL` (unclear/RAG miss) ticket with transcript link. | Internal Service Token |

## 2. Telephony Webhooks
- `POST /webhooks/twilio/answer` → Plays prompt (*"Press 1 to confirm, 2 to cancel, 3 to reschedule."*) with 8s timeout.
- `POST /webhooks/twilio/dtmf` → Captures digit (`1`/`2`/`3`/wrong key/`NO_ANSWER`), routes to speech `<Gather>` (`en-IN` / `hi-IN`).
- `POST /webhooks/twilio/details` → Sends STT transcript to LangGraph `Detail → RAG → Decision/Handoff`.
- `POST /webhooks/twilio/status` → Records `completed`, `no-answer`, `busy`, `failed` for retry policy.

## 3. Database Mapping & Concurrency Control
- **PostgreSQL (transactional):** `customers` (`do_not_call`), `technicians`, `visits`, `waiting_list`, `call_responses`, `final_schedule` with `UNIQUE (technician_id, visit_date, slot_label)` preventing double-booking across concurrent calls.
- **MongoDB (audit/flex):** `call_logs` storing transcripts, extracted bilingual JSON, RAG hits/misses, agent decision logs, and `sent_to_human` index for instant support-queue polling.

## 4. Failure Handling & Compliance
| Failure Mode | Handling Strategy |
|---|---|
| Customer doesn't answer / busy | Exponential retry: 2 attempts (e.g., +30 min, +2 hr). After final miss, keep slot provisional & notify ops. |
| Wrong DTMF key | Reprompt politely once, save `wrong_key`, schedule human callback if repeated. |
| LLM / RAG timeout or error | Circuit breaker falls back to deterministic parser or routes cleanly to `human_handoff` (never silent drop). |
| Booking Platform webhook 5xx | Outbox pattern + retry queue (3 retries with backoff), then Dead-Letter Queue (DLQ) + Slack alert. |
| Duplicate webhook delivery | Deduplicate via `Idempotency-Key: {call_sid}:{event_type}`. |
| Double-booking race condition | PostgreSQL `UNIQUE (technician_id, visit_date, slot_label)` rejects second write; Decision Agent offers nearest open slot. |
| Regulatory / Privacy (DND) | Immediate `do_not_call = TRUE` check before every outbound dial; redact PII before external logs. |
