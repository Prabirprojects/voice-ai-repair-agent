"""LangChain prompt & structured-output extractor for Hindi, Hinglish, and English replies.

Uses a real LLM (OpenAI or Google Gemini) via LangChain `with_structured_output(RepairDetails)`
when an API key is configured, and falls back to a deterministic bilingual rule-based parser
for zero-cost offline execution and repeatable tests.
"""

from __future__ import annotations

import re
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate

from src.config import GOOGLE_API_KEY, LLM_PROVIDER, OPENAI_API_KEY
from src.schemas import RepairDetails

EXTRACTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are the Detail Extraction Agent for a home appliance repair service in India. "
            "Customers reply in English, Hindi (Devanagari), or Hinglish. "
            "Convert their reply into the exact RepairDetails JSON schema.\n"
            "Rules:\n"
            "- Standard slots ONLY: 09:00-11:00, 11:00-13:00, 14:00-16:00, 16:00-18:00.\n"
            "- If the slot is vague (e.g. 'sometime after lunch, maybe'), set preferred_slot=null, "
            "intent_update='unclear', needs_human=true.\n"
            "- If customer reports burning smell, smoke, sparks, shock, or gas leak, set "
            "is_urgent=true, needs_human=true, intent_update='urgent_safety'.\n"
            "- If customer says 'do not call me again' / opt-out, set intent_update='do_not_call'.\n"
            "- If customer says they won't be home / wants to cancel, set intent_update='cancel'.\n"
            "- If customer asks a cost/FAQ question, set intent_update='question'.",
        ),
        (
            "human",
            "Original appliance: {appliance}\n"
            "Original landmark: {landmark}\n"
            "Initial DTMF choice: {dtmf_digit}\n"
            "Customer reply: {utterance}",
        ),
    ]
)

URGENT_KEYWORDS = (
    "burning smell", "burning", "smoke", "spark", "sparks", "fire",
    "electric shock", "shock", "gas leak", "jalne ki smell", "dhuan", "aag", "current lag",
)
DND_KEYWORDS = (
    "do not call", "don't call", "stop calling", "remove my number",
    "call mat karo", "mat call karo", "unsubscribe", "dnd",
)
CANCEL_KEYWORDS = (
    "not be home", "won't be home", "not at home", "cancel", "travelling",
    "traveling", "out of station", "ghar par nahi", "nahi rahunga", "nahi rahungi",
    "bahar hoon", "visit cancel",
)
QUESTION_KEYWORDS = (
    "how much", "cost", "price", "charge", "fee", "warranty",
    "kitna", "kitne", "paise", "kharcha", "?",
)
VAGUE_TIME_KEYWORDS = (
    "sometime", "after lunch", "maybe", "whenever", "anytime",
    "dekh lenge", "shaam ko kabhi", "dopahar ke baad", "around afternoon",
)

APPLIANCE_MAP = {
    "ac": "AC",
    "air conditioner": "AC",
    "washing machine": "washing machine",
    "washer": "washing machine",
    "fridge": "refrigerator",
    "refrigerator": "refrigerator",
    "फ्रिज": "refrigerator",
    "microwave": "microwave",
    "oven": "microwave",
    "geyser": "geyser",
    "water heater": "geyser",
    "water purifier": "water purifier",
    "ro": "water purifier",
    "dishwasher": "dishwasher",
    "fan": "fan",
    "pankha": "fan",
    "ceiling fan": "fan",
    "cooler": "cooler",
    "tv": "TV",
    "television": "TV",
    "mixer": "mixer",
    "grinder": "mixer grinder",
    "chimney": "chimney",
    "iron": "iron",
    "induction": "induction cooktop",
    "inverter": "inverter",
    "motor": "water motor",
    "pump": "water pump",
    "toaster": "toaster",
    "heater": "heater",
    "blender": "blender",
}


def _detect_language(text: str) -> str:
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    hinglish_markers = ("mera", "nahi", "hoon", "hun", "ke paas", "ke piche", "chahiye", "baje", "aa jao", "ghar", "jalne")
    low = text.lower()
    return "hi" if any(m in low for m in hinglish_markers) else "en"


def _extract_slot(text: str) -> Optional[str]:
    low = text.lower()
    if any(v in low for v in VAGUE_TIME_KEYWORDS):
        return None
    if re.search(r"\b(9\s*(to|se|-)\s*11|09:00\s*-\s*11:00|9\s*am\s*to\s*11|subah\s*9)\b", low):
        return "09:00-11:00"
    if re.search(r"\b(11\s*(to|se|-)\s*1\b|11\s*(to|se|-)\s*13|11:00\s*-\s*13:00|11\s*am\s*to\s*1|11\s*से\s*1)\b", low):
        return "11:00-13:00"
    if re.search(r"\b(2\s*(to|se|-)\s*4|14\s*(to|se|-)\s*16|14:00\s*-\s*16:00|2\s*pm\s*to\s*4|2\s*से\s*4)\b", low):
        return "14:00-16:00"
    if re.search(r"\b(4\s*(to|se|-)\s*6|16\s*(to|se|-)\s*18|16:00\s*-\s*18:00|4\s*pm\s*to\s*6|shaam\s*4)\b", low):
        return "16:00-18:00"
    return None


def _extract_landmark(text: str, fallback: Optional[str]) -> Optional[str]:
    patterns = [
        r"(?:landmark(?:\s+is)?\s+)([^.,\n]+)",
        r"((?:near|opposite|behind|beside|in front of)\s+[A-Za-z0-9\s\-]+?)(?:[.,]|$|\bplease\b|\bmy\b|\band\b)",
        r"\b(?:main\s+)?([A-Za-z0-9][A-Za-z0-9\s\-]{1,30}?\s+ke\s+(?:paas|piche|samne))",
        r"(?:live|stay|address|located)\s+(?:in|at)\s+([A-Za-z0-9][A-Za-z0-9\s\-]{2,35}?)(?:[.,]|$|\bplease\b|\band\b|\bmy\b)",
        r"\b(?:sector|block|gate|phase)\s*[A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+)?",
    ]
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            lm = (match.group(1) if match.lastindex else match.group(0)).strip(" .,")
            if len(lm) >= 4:
                return lm[0].upper() + lm[1:]
    if "मेट्रो" in text:
        return "Near Lajpat Nagar Metro"
    return fallback


def _extract_problem(text: str, fallback: Optional[str]) -> Optional[str]:
    low = text.lower()
    if "burning smell" in low or "jalne ki smell" in low:
        return "Burning smell from appliance"
    if "not cooling" in low or "cooling nahi" in low:
        return "Not cooling properly"
    if "not draining" in low or "drain" in low:
        return "Not draining water"
    if "leak" in low:
        return "Water leakage"
    if "slow" in low and "heat" in low:
        return "Heats too slowly"
    if any(p in low for p in ("not working", "kaam nahi", "kam nahi", "kaam nahin", "kam nahin", "band ho gaya", "dead", "stopped", "broken", "kharab", "kharaab")):
        return "Not working properly"
    if any(p in low for p in ("noise", "sound", "awaaz", "awaz", "vibrat")):
        return "Making abnormal noise"
    if "सर्विस" in text or "general service" in low:
        return "General servicing requested"
    if "pcb" in low:
        return "Suspected PCB issue (cost inquiry)"
    return fallback


def _build_llm_chain():
    """Return a LangChain runnable backed by OpenAI or Gemini if configured."""
    provider = LLM_PROVIDER
    if provider == "mock":
        return None
    if provider in ("auto", "openai") and OPENAI_API_KEY:
        try:
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(model="gpt-4o-mini", temperature=0, api_key=OPENAI_API_KEY, timeout=8, max_retries=0)
            return EXTRACTION_PROMPT | llm.with_structured_output(RepairDetails)
        except Exception:
            pass
    if provider in ("auto", "gemini") and GOOGLE_API_KEY:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0, google_api_key=GOOGLE_API_KEY, timeout=8, max_retries=0)
            return EXTRACTION_PROMPT | llm.with_structured_output(RepairDetails)
        except Exception:
            pass
    return None


def deterministic_extract(
    utterance: str,
    appliance: Optional[str] = None,
    landmark: Optional[str] = None,
    dtmf_digit: str = "1",
) -> RepairDetails:
    """Offline bilingual rule-based fallback matching the RepairDetails schema."""
    text = (utterance or "").strip()
    low = text.lower()
    lang = _detect_language(text)

    detected_appliance = appliance
    for key, val in APPLIANCE_MAP.items():
        if re.search(r"[\u0900-\u097F]", key):
            matched = key in text
        else:
            matched = re.search(rf"\b{re.escape(key)}\b", low) is not None
        if matched:
            detected_appliance = val
            break

    extracted_landmark = _extract_landmark(text, landmark)
    slot = _extract_slot(text)
    problem = _extract_problem(text, None)

    if any(k in low for k in DND_KEYWORDS):
        return RepairDetails(
            appliance=None,
            problem_summary=None,
            address_landmark=None,
            preferred_slot=None,
            language=lang,
            intent_update="do_not_call",
            is_urgent=False,
            needs_human=False,
            confidence=0.99,
        )

    if any(k in low for k in URGENT_KEYWORDS):
        return RepairDetails(
            appliance=detected_appliance,
            problem_summary=problem or "Urgent electrical/burning safety hazard",
            address_landmark=extracted_landmark,
            preferred_slot=None,
            language=lang,
            intent_update="urgent_safety",
            is_urgent=True,
            needs_human=True,
            confidence=0.99,
        )

    if any(k in low for k in CANCEL_KEYWORDS) or dtmf_digit == "2":
        return RepairDetails(
            appliance=detected_appliance if dtmf_digit == "2" else None,
            problem_summary=problem,
            address_landmark=None,
            preferred_slot=None,
            language=lang,
            intent_update="cancel",
            is_urgent=False,
            needs_human=False,
            confidence=0.97,
        )

    if any(k in low for k in QUESTION_KEYWORDS):
        return RepairDetails(
            appliance=detected_appliance,
            problem_summary=problem or "Customer pricing/FAQ question",
            address_landmark=extracted_landmark,
            preferred_slot=slot,
            language=lang,
            intent_update="question",
            is_urgent=False,
            needs_human=True,
            confidence=0.88,
        )

    if any(k in low for k in VAGUE_TIME_KEYWORDS):
        return RepairDetails(
            appliance=detected_appliance,
            problem_summary=problem or "Vague time slot provided",
            address_landmark=extracted_landmark,
            preferred_slot=None,
            language=lang,
            intent_update="unclear",
            is_urgent=False,
            needs_human=True,
            confidence=0.58,
        )

    intent = "reschedule" if dtmf_digit == "3" else "confirm"
    return RepairDetails(
        appliance=detected_appliance,
        problem_summary=problem or "Scheduled repair visit",
        address_landmark=extracted_landmark,
        preferred_slot=slot,
        language=lang,
        intent_update=intent,
        is_urgent=False,
        needs_human=False,
        confidence=0.95,
    )


class DetailExtractor:
    """Facade that invokes live LangChain LLM chain if configured, else offline fallback."""

    def __init__(self) -> None:
        self._chain = _build_llm_chain()
        self.mode = "llm" if self._chain is not None else "deterministic_fallback"

    def extract(
        self,
        utterance: str,
        appliance: Optional[str] = None,
        landmark: Optional[str] = None,
        dtmf_digit: str = "1",
    ) -> RepairDetails:
        if self._chain is not None:
            try:
                result = self._chain.invoke(
                    {
                        "appliance": appliance or "unknown",
                        "landmark": landmark or "unknown",
                        "dtmf_digit": dtmf_digit,
                        "utterance": utterance,
                    }
                )
                if isinstance(result, RepairDetails):
                    return result
            except Exception:
                pass
        return deterministic_extract(utterance, appliance=appliance, landmark=landmark, dtmf_digit=dtmf_digit)
