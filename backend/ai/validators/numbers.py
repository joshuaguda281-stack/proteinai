"""Number guard (architecture.md section 3, rule 2).

A number a claim states about a price, nutrient, dose or temperature must appear in the supplied context, a tool result
or a retrieved passage. This helper finds numbers that do not. Capabilities that state such numbers (Phase 2 onward)
call it and drop or downgrade the claim. Phase 1 capabilities do not state them, so it is not wired into a route yet.
"""
import re

_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")


def _norm(token: str) -> str:
    token = token.replace(",", ".")
    if "." in token:
        token = token.rstrip("0").rstrip(".")
    return token


_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def numbers_in(text: str) -> set[str]:
    """The numbers in a text. "1,250.50" and "1250.50" are the same number."""
    return {_norm(m) for m in _NUMBER.findall(_THOUSANDS.sub("", text or ""))}


def unsupported_numbers(claim_text: str, *supporting_texts: str) -> set[str]:
    """Numbers in claim_text that appear in none of the supporting texts."""
    supported: set[str] = set()
    for text in supporting_texts:
        supported |= numbers_in(text)
    return numbers_in(claim_text) - supported
