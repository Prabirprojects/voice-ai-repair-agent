"""Optional Telephony Webhook Server (Twilio / Exotel compatible).

NOTE: Call ONLY your own phone number or numbers whose owners have explicitly agreed.
This FastAPI server maps live Twilio TwiML DTMF & speech webhooks directly into the
same LangGraph pipeline (`VoiceAgentGraph`) used by the local CLI / voice simulator.

Run with:
    uvicorn src.telephony:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from fastapi import FastAPI, Form
from fastapi.responses import Response

from src.db.mongo_repo import MongoRepo
from src.db.postgres_repo import PostgresRepo
from src.graph import CALL_PROMPT_TEXT, VoiceAgentGraph

app = FastAPI(title="HomeCare Voice AI Agent - Telephony Webhook API")

pg_repo = PostgresRepo()
mongo_repo = MongoRepo()
agent_graph = VoiceAgentGraph(pg_repo, mongo_repo)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "postgres_backend": pg_repo.backend,
        "mongo_backend": mongo_repo.backend,
    }


@app.post("/webhooks/twilio/answer")
def twilio_answer(visit_id: str = "V-001"):
    """Return TwiML asking the customer to press 1, 2, or 3."""
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Gather numDigits="1" action="/webhooks/twilio/dtmf?visit_id={visit_id}" method="POST" timeout="8">
    <Say language="en-IN">{CALL_PROMPT_TEXT}</Say>
  </Gather>
  <Redirect method="POST">/webhooks/twilio/dtmf?visit_id={visit_id}&amp;Digits=NO_ANSWER</Redirect>
</Response>"""
    return Response(content=twiml, media_type="application/xml")


@app.post("/webhooks/twilio/dtmf")
def twilio_dtmf(visit_id: str = "V-001", Digits: str = Form("NO_ANSWER")):
    """Collect follow-up speech for 1/3, or finalize immediately for 2 / wrong key / no answer."""
    if Digits in ("1", "3"):
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Gather input="speech" language="en-IN" action="/webhooks/twilio/details?visit_id={visit_id}&amp;dtmf={Digits}" method="POST" speechTimeout="auto">
    <Say language="en-IN">Please state the appliance problem, address landmark, and preferred time slot in Hindi or English.</Say>
  </Gather>
</Response>"""
        return Response(content=twiml, media_type="application/xml")

    visit = pg_repo.get_visit(visit_id)
    if not visit:
        return Response(content="<Response><Say>Visit not found.</Say></Response>", media_type="application/xml")
    result, _ = agent_graph.run_call(visit, dtmf_digit=Digits, utterance="", channel="twilio_voice")
    msg = result.get("reply_message", "Thank you.")
    return Response(content=f"<Response><Say language='en-IN'>{msg}</Say></Response>", media_type="application/xml")


@app.post("/webhooks/twilio/details")
def twilio_details(visit_id: str = "V-001", dtmf: str = "1", SpeechResult: str = Form("")):
    """Receive Twilio STT speech transcript and invoke LangGraph Detail + Decision + RAG nodes."""
    visit = pg_repo.get_visit(visit_id)
    if not visit:
        return Response(content="<Response><Say>Visit not found.</Say></Response>", media_type="application/xml")
    result, _ = agent_graph.run_call(visit, dtmf_digit=dtmf, utterance=SpeechResult, channel="twilio_voice")
    msg = result.get("reply_message", "Thank you.")
    return Response(content=f"<Response><Say language='en-IN'>{msg}</Say></Response>", media_type="application/xml")
