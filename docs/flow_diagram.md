# LangGraph Agent Flow Diagram

```mermaid
flowchart TD
    START(["Outbound Call Triggered\n(10 visits for tomorrow)"]) --> CALL["1. Calling Agent\n'Press 1 to confirm, 2 to cancel, 3 to reschedule.'"]

    CALL -->|"DND flag = TRUE"| DND_END(["END: Skip Call\n(Compliance Guard)"])
    CALL -->|"No Answer / Timeout"| RETRY_END(["END: Save no_answer\nQueue retry & hold slot"])
    CALL -->|"Wrong Key (e.g. 7)"| WRONG_END(["END: Save wrong_key\nPolite message & retry"])
    CALL -->|"1 Confirm / 2 Cancel / 3 Reschedule"| DETAIL["2. Detail Agent\n(LangChain Prompt + Structured JSON)\nAccepts Hindi / Hinglish / English"]

    DETAIL -->|"Do Not Call"| DND_SAVE(["END: Set do_not_call=TRUE\nin PostgreSQL + Log Mongo"])
    DETAIL -->|"Urgent Safety\n(burning smell, smoke, spark)"| HANDOFF["Human Handoff Node\n(URGENT / NORMAL Queue\n+ Mongo sent_to_human=true)"]
    DETAIL -->|"Unclear / Vague Slot\n('after lunch, maybe')"| HANDOFF
    DETAIL -->|"Question (cost / FAQ)"| RAG["FAQ & Price List RAG Node\n(data/faq_and_prices.md)"]

    RAG -->|"Grounded Answer Found"| DECIDE["3. Decision Agent\nBuild Tomorrow's Schedule\n3 Techs + 4 Waitlist"]
    RAG -->|"Miss / Unknown Repair Cost"| HANDOFF

    DETAIL -->|"Confirm / Cancel / Reschedule\n(incl. intent flip: 1 then cancel)"| DECIDE

    DECIDE -->|"Cancelled"| WL["Free Slot -> Promote Waitlist\n(one-line reason logged)"]
    DECIDE -->|"Slot Available"| BOOK["Insert final_schedule\nUNIQUE(tech, date, slot)"]
    DECIDE -->|"Slot Full"| ALT["Offer Nearest Open Slots\n+ Flag Human Confirmation"]

    WL --> DB[("PostgreSQL + MongoDB")]
    BOOK --> DB
    ALT --> DB
    HANDOFF --> DB
    DB --> END(["END + LangSmith Trace"])
```

## Key Routing Guarantees
1. **Intent flips are respected:** Pressing `1` and later saying *"Actually, I will not be home"* cancels the booking and promotes a waiting-list customer automatically.
2. **Safety always preempts scheduling:** Keywords like `burning smell`, `smoke`, `spark`, or `gas leak` immediately give safety instructions and escalate as `URGENT`.
3. **No hallucinated pricing:** Unknown repair cost inquiries bypass price guessing via strict RAG gating and escalate cleanly to a human specialist.
4. **No double-booking:** Enforced both in `decision_agent` logic and by the PostgreSQL `UNIQUE (technician_id, visit_date, slot_label)` constraint.
