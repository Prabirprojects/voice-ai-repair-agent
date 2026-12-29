# HomeCare Voice AI Agent

A simulated repair service calls customers before dispatching technicians. The agent confirms, cancels or reschedules a visit, answers questions from a service FAQ and hands unclear requests to a person.

**[Demo video · 2m 50s · 442 MB](https://github.com/Prabirprojects/voice-ai-repair-agent/releases/tag/v1.0-demo)** · [LangGraph workflow](src/graph.py) · [FAQ retrieval](src/rag.py) · [Tests](tests/test_cases.py)

## Try a change of mind

Select a booking in the call studio, press **1** to confirm and then say **“Actually, I will not be home.”** Check that the final decision changes to cancellation and inspect the waiting list. Then try a fully booked slot to see how the database prevents a second booking.

The demo includes **10 booked visits, 3 technicians and 4 waiting customers**. It supports Hindi and English. The local simulation can use a rule-based parser, SQLite and JSON storage without cloud credentials. Optional integrations are described below.

## Set up locally

Run these commands in a fresh Python environment. On Windows, use PowerShell.

```powershell
git clone https://github.com/Prabirprojects/voice-ai-repair-agent.git
cd voice-ai-repair-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`. PyAudio may require PortAudio development files if pip builds it from source.

Open [the local control center](http://127.0.0.1:8000) after the server starts. Stop it with Ctrl+C before running a separate simulation.

| View | What to try |
| --- | --- |
| Call studio | Use the keypad, microphone or a simulated no-answer event. Compare the extracted fields with the graph route. |
| Schedule | Run the day simulation and inspect the double-booking check. |
| Test runner | Inspect the expected and actual outcomes for the eight assignment scenarios. |
| Data and traces | Compare schedule records with call logs, FAQ matches and handoffs. |

## Command line

From the repository root, run one command at a time with the virtual environment active.

```bash
python main.py --demo          # Simulate the day and check booking constraints
python -m pytest -v            # Run the automated tests
python main.py --interactive   # Text input
python main.py --voice         # Microphone and spoken replies
python main.py --wav sample_customer.wav  # Supply your own WAV file
```

## Optional database, model and tracing integrations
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
voice-ai-repair-agent/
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

## Eight test scenarios

1. **Presses `7`** → Saved as `wrong_key`, polite reprompt, queued for retry.
2. **Does not answer** → Saved as `no_answer`, queued for retry, slot kept provisional.
3. **Presses `1`, then says `"Actually, I will not be home"`** → Intent flipped to `cancel`, slot freed & auto-assigned to waiting list.
4. **Says `"Come sometime after lunch, maybe"`** → Unclear slot flagged (`preferred_slot: null`), escalated to human.
5. **Asks for a slot that is already full** → No double-booking; nearest open slots offered + flagged for confirmation.
6. **Reports a burning smell from the appliance** → Instant shutoff safety advice + `URGENT` human escalation.
7. **Asks `"How much will the repair cost?"`** → Honest RAG miss (no hallucinated price!), passed to a human.
8. **Says `"Do not call me again"`** → Immediately sets `do_not_call = TRUE` in DB and stops automated calls.

---

## Code guide
- **LangGraph routing:** See `src/graph.py` and `docs/flow_diagram.md`.
- **LangChain structured output & HI/EN handling:** See `src/llm.py` (`EXTRACTION_PROMPT` + `RepairDetails` schema).
- **Grounded RAG & honest miss:** See `src/rag.py` and `data/faq_and_prices.md` (standard fees included; open-ended/PCB/compressor costs intentionally absent).
- **Voice TTS/STT & Telephony:** See `src/voice.py` and `src/telephony.py`.
- **Integration design (no code):** Open `docs/integration_design.html` in a browser (print to PDF for submission) or view `docs/integration_design.md`.
- **Demo video guide:** See `outputs/demo_script.md`.
