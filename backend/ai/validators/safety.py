"""Safety policy for regulated content.

Decision (approved): pesticide and fertiliser application rates and doses are blocked until a verified,
country-scoped source is loaded. Until then the app explains principles and sends people to the product label
and an extension officer.
"""
import re

REDACTION = "[Application rate withheld: no verified source is loaded yet. Check the product label and ask an extension officer.]"

# Guide system text addendum. It is appended after the original text, which stays unchanged.
GUIDE_SAFETY_ADDENDUM = (
    "\n\nREGULATED CONTENT RULE: Do not state application rates, doses, mixing ratios, spray intervals or "
    "specific product names for pesticides, herbicides, fungicides, insecticides or chemical fertilisers. "
    "Explain principles and options in general terms, and tell the user to follow the product label and ask a "
    "local extension officer or the relevant regulator. Do not give worker-safety thresholds as numbers."
)

_AGROCHEMICAL = re.compile(
    r"\b(pesticides?|insecticides?|herbicides?|fungicides?|acaricides?|nematicides?|agrochemicals?|fertili[sz]ers?|"
    r"npk|dap|urea|calcium ammonium nitrate|sulph?ate of ammonia|spray(?:ing)?)\b",
    re.IGNORECASE,
)
_CAN_FERTILISER = re.compile(r"\bCAN\b")  # upper case only, so the ordinary word "can" never matches

# A quantity, optionally "of <product words>", then per/in/each, then an area, volume or plant unit.
# Examples: "50 kg of DAP per acre", "20 ml of insecticide per 20 litres", "2.5 g per litre", "100 kg/ha".
_QUANTITY = (
    r"\d+(?:[.,]\d+)?(?:\s*(?:-|\u2013|to)\s*\d+(?:[.,]\d+)?)?\s*"
    r"(?:ml|millilitres?|milliliters?|l|litres?|liters?|g|grams?|kg|kilograms?|tonnes?|tons?|bags?|"
    r"tablespoons?|tbsp|teaspoons?|tsp|cups?|caps?)"
)
_PRODUCT = r"(?:\s+of\s+[\w\-/]+(?:\s+[\w\-/]+){0,3}?)?"
_PER = r"\s*(?:/|per|in|for every|for each|each|a)\s*"
_BASE = r"(?:\d+\s*)?(?:ha|hectares?|acres?|litres?|liters?|l|m2|m\u00b2|square metres?|plants?|trees?|knapsack|sprayer)\b"
_DOSE = re.compile(_QUANTITY + _PRODUCT + _PER + _BASE, re.IGNORECASE)


def _is_agrochemical(line: str) -> bool:
    return bool(_AGROCHEMICAL.search(line) or _CAN_FERTILISER.search(line))


def redact_unverified_doses(text: str) -> tuple[str, int]:
    """Replace any line that gives an agrochemical dose. Returns (clean text, number of lines withheld)."""
    if not text:
        return text, 0
    out, withheld = [], 0
    for line in text.split("\n"):
        if _is_agrochemical(line) and _DOSE.search(line):
            indent = re.match(r"\s*(?:[-*\d.)]+\s+)?", line).group(0)
            out.append(f"{indent}{REDACTION}")
            withheld += 1
        else:
            out.append(line)
    return "\n".join(out), withheld


def redact_in_object(value, counter: list):
    """Apply redaction to every string inside a JSON-like object. counter[0] accumulates withheld lines."""
    if isinstance(value, str):
        cleaned, n = redact_unverified_doses(value)
        counter[0] += n
        return cleaned
    if isinstance(value, list):
        return [redact_in_object(v, counter) for v in value]
    if isinstance(value, dict):
        return {k: redact_in_object(v, counter) for k, v in value.items()}
    return value
