# HomeCare Voice AI Agent (AI/ML Intern Assignment)

> **Project Motto:** Confirm every repair visit before the technician leaves — so no one drives to a locked or unready home.

A complete, runnable **LangGraph + LangChain + RAG + PostgreSQL + MongoDB + LangSmith** Voice AI Agent system for a home appliance repair service (**10 booked visits**, **3 technicians**, **4 waiting-list customers**), including **Text-to-Speech (TTS)**, **Speech-to-Text (STT)**, an optional **Twilio/Exotel telephony webhook server**, **all 8 required test cases**, **10 Hindi/English JSONL fine-tuning samples**, and a **1-page integration design**.

---

## One-Click Interactive Demo (Best for Reviewers!)

Double-click **`start_demo.bat`** on Windows (or run `python app.py`) — it opens the **HomeCare Voice AI Control Center** automatically at `http://127.0.0.1:8000`:

- **Live Voice Call Studio:** Pick any booking (or override appliance/landmark freely), press real **DTMF keys (`1`, `2`, `3`, `7`, No Answer)**, **speak via browser mic** in Hindi/English, hear replies via TTS, and watch the **LangGraph nodes light up live** alongside the extracted JSON.
- **Schedule Matrix & Full Day:** One-click simulation of all **10 visits + 3 technicians + 4 waitlist**, plus a live **"Test Double-Booking Lock"** button proving the DB `UNIQUE` constraint blocks duplicate slots atomically.
- **All 8 Test Cases Runner:** Run all 8 required PDF test cases with one click and inspect Pass/Status badges, reasons, and replies.
- **PostgreSQL & MongoDB Inspector:** View the live schedule SQL query output, `db.call_logs.find({ sent_to_human: true })`, and raw MongoDB JSON documents.
- **FAQ RAG, 10 JSONL Samples, LangSmith Traces & 1-Page Integration Design:** Built right into tabs!

## Quick Start (Windows PowerShell)

```powershell
cd C:\voice_ai_agent
.\.venv\Scripts\activate

# 0. Launch the Interactive Web Control Center (recommended!)
python app.py

# 1. Run full CLI simulation (10 visits + 4 waitlist) + all 8 test cases + DB constraint check
python main.py --demo

# 2. Run automated pytest verification suite
pytest -v

# 3. Interactive text simulator
python main.py --interactive

# 4. Interactive LIVE voice simulator (uses TTS pyttsx3 + microphone STT)
python main.py --voice

# 5. Process a recorded WAV audio file via STT
python main.py --wav sample_customer.wav
```

### Optional: Real PostgreSQL, MongoDB, LLM & LangSmith Cloud
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
- **Real PostgreSQL & MongoDB (with Docker):**
  ```powershell
  docker compose up -d
  ```
  When PostgreSQL/MongoDB are unreachable or unconfigured, the app **automatically falls back** to local **SQLite** (enforcing the exact same `UNIQUE(technician_id, visit_date, slot_label)` constraint!) and a **JSON document store** (`outputs/mongo_call_logs.json`) so everything runs instantly out of the box.
- **Live LLM (OpenAI / Gemini):** Set `OPENAI_API_KEY` or `GOOGLE_API_KEY`. When unset, the LangChain extractor falls back cleanly to a deterministic bilingual (Hindi/Hinglish/English) parser.
- **Live LangSmith Cloud Traces:** Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=<your_key>`, then re-run `python main.py --demo`. Offline LangSmith-schema trace snapshots are always exported to `traces/success_trace.json` and `traces/failed_trace.json`.
- **Optional Twilio Telephony Webhook Server** *(call ONLY your own or consented phone numbers)*:
  ```powershell
  uvicorn src.telephony:app --host 0.0.0.0 --port 8000
  ```

---

## Project Structure

```text
C:\voice_ai_agent\
├── app.py                         # Interactive Web Control Center (FastAPI + browser UI)
├── start_demo.bat                 # One-click Windows launcher for the Control Center
├── static/
│   └── index.html                 # Single-page live dashboard (keypad, mic, matrix, tests)
├── main.py                        # CLI runner (--demo, --tests, --interactive, --voice, --wav)
├── docker-compose.yml             # Real PostgreSQL 16 + MongoDB 7 services
├── requirements.txt
├── .env.example
├── data/
│   ├── mock_data.py               # 10 visits, 3 techs, 4 waitlist, 8 test cases
│   ├── faq_and_prices.md          # Short FAQ & standard price list for RAG
│   └── finetuning_samples.jsonl   # 10 Hindi/Hinglish/English -> JSON examples
├── db/
│   ├── postgres_schema.sql        # Full DDL + UNIQUE constraint + schedule SQL query
│   └── mongo_queries.js           # Sample Mongo doc + human-handoff query
├── docs/
│   ├── flow_diagram.md            # LangGraph Mermaid flow diagram
│   ├── integration_design.md      # 1-page integration design (APIs, webhooks, failures)
│   └── integration_design.html    # Printable visual 1-page integration diagram
├── outputs/
│   ├── tomorrow_schedule.md       # Generated SQL schedule + Mongo sample + handoffs
│   ├── test_case_results.md       # Generated results table for all 8 test cases
│   ├── test_case_results.json     # Full structured outputs for all 8 test cases
│   └── demo_script.md             # 3-minute demo video recording guide
├── traces/
│   ├── success_trace.json         # Successful confirmed-visit trace snapshot
│   └── failed_trace.json          # Failed wrong-key (7) trace snapshot
├── src/
│   ├── config.py                  # Env & path configuration
│   ├── schemas.py                 # Pydantic RepairDetails, RAGAnswer, LangGraph CallState
│   ├── voice.py                   # Offline TTS (pyttsx3) + STT (SpeechRecognition)
│   ├── llm.py                     # LangChain prompt + structured output + HI/EN fallback
│   ├── rag.py                     # LangChain BaseRetriever FAQ/price-list RAG
│   ├── graph.py                   # LangGraph StateGraph (Calling, Detail, RAG, Decision, Handoff)
│   ├── telephony.py               # Optional FastAPI Twilio/Exotel webhook server
│   ├── tracing.py                 # LangSmith env setup + trace JSON exporter
│   └── db/
│       ├── postgres_repo.py       # Real psycopg PostgreSQL + SQLite fallback
│       └── mongo_repo.py          # Real pymongo MongoDB + JSON fallback
└── tests/
    └── test_cases.py              # pytest suite (all 8 cases, RAG, UNIQUE constraint, JSONL)
```

---

## Why PostgreSQL vs MongoDB?

| Database | What We Store | Why It Belongs Here |
|---|---|---|
| **PostgreSQL** | Customers (`do_not_call`), technicians, visits, waiting list, call responses, final schedule | Strongly structured relational data with foreign keys and **ACID transactions**. Lets us enforce `UNIQUE (technician_id, visit_date, slot_label)` on `final_schedule` so **two customers can never book the same technician slot**, even under concurrent calls. |
| **MongoDB** | Call transcripts, extracted JSON, RAG hits/misses, agent decision logs | Semi-structured, variable-length nested documents that differ per call (e.g., short wrong-key call vs. multi-turn urgent escalation with safety metadata). Easy to index and query `{ sent_to_human: true }` for the support queue without schema migrations. |

### How Double-Booking Is Prevented
1. **Application layer (`src/graph.py`):** `decision_agent` queries booked technicians for `(visit_date, slot_label)` before assigning a technician. If all 3 technicians are booked, it offers the nearest open slots instead.
2. **Database layer (`db/postgres_schema.sql`):**
   ```sql
   CONSTRAINT uq_technician_date_slot UNIQUE (technician_id, visit_date, slot_label)
   ```
   Even under a race condition between two simultaneous calls, the database strictly rejects any duplicate insert with an integrity error. `python main.py --demo` actively tests and proves this!

---

## Test Cases Covered (All 8/8)

1. **Presses `7`** → Saved as `wrong_key`, polite reprompt, queued for retry.
2. **Does not answer** → Saved as `no_answer`, queued for retry, slot kept provisional.
3. **Presses `1`, then says `"Actually, I will not be home"`** → Intent flipped to `cancel`, slot freed & auto-assigned to waiting list.
4. **Says `"Come sometime after lunch, maybe"`** → Unclear slot flagged (`preferred_slot: null`), escalated to human.
5. **Asks for a slot that is already full** → No double-booking; nearest open slots offered + flagged for confirmation.
6. **Reports a burning smell from the appliance** → Instant shutoff safety advice + `URGENT` human escalation.
7. **Asks `"How much will the repair cost?"`** → Honest RAG miss (no hallucinated price!), passed to a human.
8. **Says `"Do not call me again"`** → Immediately sets `do_not_call = TRUE` in DB and stops automated calls.

---

## 20-Minute Review Walkthrough Notes
- **LangGraph routing:** See `src/graph.py` and `docs/flow_diagram.md`.
- **LangChain structured output & HI/EN handling:** See `src/llm.py` (`EXTRACTION_PROMPT` + `RepairDetails` schema).
- **Grounded RAG & honest miss:** See `src/rag.py` and `data/faq_and_prices.md` (standard fees included; open-ended/PCB/compressor costs intentionally absent).
- **Voice TTS/STT & Telephony:** See `src/voice.py` and `src/telephony.py`.
- **Integration design (no code):** Open `docs/integration_design.html` in a browser (print to PDF for submission) or view `docs/integration_design.md`.
- **Demo video guide:** See `outputs/demo_script.md`.
