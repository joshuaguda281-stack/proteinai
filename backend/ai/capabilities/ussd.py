"""Capability ussd.guide: short, fixed-question guidance for USSD. It reuses the existing Bedrock call and safety rules."""
import re
import unicodedata
from backend.ai.llm import call_model
from backend.ai.orchestrator import CapabilityResult
from backend.ai.prompts.ussd import PROTEIN_NAMES, QUESTIONS, USSD_SYSTEM, ussd_prompt
from backend.ai.provenance import claim
from backend.ai.validators.safety import redact_unverified_doses
from backend.core.config import BEDROCK_MODEL_ID

MAX_ANSWER_CHARS = 600
NOTE = "General advice only. Confirm with an extension officer."


def to_plain_ussd(text: str) -> str:
    """Plain ASCII on one line. Basic handsets and some gateways garble markdown, accents and line breaks."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[*#_`>~|\[\]{}]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def trim_to_sentence(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("."))
    return cut[: end + 1] if end > limit * 0.5 else cut.rsplit(" ", 1)[0].rstrip(",;:") + "."


async def run_ussd_guidance(topic: str, protein: str | None) -> CapabilityResult:
    if topic not in QUESTIONS or (protein is not None and protein not in PROTEIN_NAMES):
        raise ValueError("Unknown USSD guidance request.")
    answer = await call_model([{"text": ussd_prompt(topic, protein)}], USSD_SYSTEM, 350)
    text, withheld = redact_unverified_doses(str(answer))
    text = trim_to_sentence(to_plain_ussd(text), MAX_ANSWER_CHARS)
    if not text:
        raise ValueError("The model returned no text.")
    text = f"{text} {NOTE}"
    return CapabilityResult(
        payload={"success": True, "model": BEDROCK_MODEL_ID, "guidance": text},
        claims=[claim(text, "ai_generated", topic=topic)],
        flags=["unverified_dose_withheld"] if withheld else [],
        usage=getattr(answer, "usage", None), validation={"doses_withheld": withheld},
    )
