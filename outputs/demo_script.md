# 3-Minute Demo Video Script & Recording Guide

> **Note:** You record this 3-minute screen recording yourself (e.g., using **OBS Studio**, **Loom**, or **Windows Game Bar `Win + G`**). Everything below is ready to show directly on screen!

## Pre-Recording Checklist (2 min setup)
1. Open terminal in `C:\voice_ai_agent` with `.venv` active.
2. Run `python main.py --demo` once beforehand to verify clean output.
3. Open these 4 tabs in VS Code / Browser so you can switch smoothly:
   - Terminal (for `python main.py --demo` and `pytest`)
   - `docs/integration_design.html` (in browser) & `docs/flow_diagram.md`
   - `outputs/tomorrow_schedule.md` & `outputs/test_case_results.md`
   - `traces/success_trace.json` & `traces/failed_trace.json` (or your live LangSmith dashboard if you added an API key)

---

## Timeline (Total: 3:00)

| Time | What to Show on Screen | What to Say (Simple Points) |
|---|---|---|
| **0:00 – 0:25** | `README.md` + `docs/flow_diagram.md` | "Hi, this is my Voice AI Agent for home appliance repairs. Motto: confirm every visit before the technician leaves. I built 3 agents in LangGraph — Calling, Detail, and Decision — plus a FAQ/price-list RAG node and a human handoff." |
| **0:25 – 1:10** | Terminal: run `python main.py --demo` | "Here's the full simulation for tomorrow: 10 booked visits, 3 technicians, and 4 waiting-list customers. You can see Hindi and English replies converted to structured JSON, cancellations automatically backfilled from the waitlist, and the double-booking database constraint actively rejecting a duplicate slot." |
| **1:10 – 1:55** | `outputs/test_case_results.md` | "Next, all 8 required test cases: wrong key 7, no answer, pressing 1 then cancelling, vague 'after lunch maybe', full slot with open alternatives, urgent burning smell alert, unknown repair cost RAG miss without hallucinating, and 'do not call me again' setting `do_not_call=TRUE` in Postgres." |
| **1:55 – 2:25** | `outputs/tomorrow_schedule.md` + `db/postgres_schema.sql` + `db/mongo_queries.js` | "PostgreSQL holds structured transactional tables and enforces `UNIQUE(technician_id, visit_date, slot_label)`. MongoDB stores flexible call transcripts, extracted JSON, and decision logs — and here's the query finding every case sent to a human." |
| **2:25 – 2:45** | `traces/success_trace.json` & `traces/failed_trace.json` (or LangSmith UI) | "Here are the two LangSmith traces: one successful confirmed call and one failed wrong-key call showing the full node trace and error metadata." |
| **2:45 – 3:00** | `docs/integration_design.html` + `data/finetuning_samples.jsonl` | "Finally, here's my 1-page integration design showing APIs, Twilio webhooks, DB ownership, retries, DLQ, and DND compliance — plus the 10 Hindi/English JSONL fine-tuning samples. Thanks!" |

## Tip for Optional Voice Clip (10 extra seconds)
If you want to show live Text-to-Speech + Speech-to-Text on camera, run:
```powershell
.\.venv\Scripts\python.exe main.py --voice
```
(It speaks the prompt aloud using `pyttsx3`, listens via your mic using `SpeechRecognition`, and falls back to typing if no microphone is available.)
