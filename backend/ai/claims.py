"""Turn capability output into trust-labelled claims (architecture.md section 3)."""
from backend.ai.provenance import claim


def build_analysis_claims(analysis: dict) -> list[dict]:
    """Label what came from the photo, what the user said, and what the AI inferred."""
    claims = []
    ident = analysis.get("identification") or {}
    name = ident.get("common_name") or "Unknown"
    sci = ident.get("scientific_name")
    label = f"{name} ({sci})" if sci and sci != "Unknown" else name
    summary = f"Likely identification: {label}."
    if ident.get("reasoning"):
        summary += f" {ident['reasoning']}"
    claims.append(claim(summary, "ai_generated", topic="identification", confidence=ident.get("confidence")))

    for text in analysis.get("visible_observations") or []:
        claims.append(claim(text, "image_observation", topic="observation"))
    for text in analysis.get("user_reported_observations") or []:
        claims.append(claim(text, "user_submitted", topic="observation"))
    for issue in analysis.get("potential_issues") or []:
        text = issue.get("issue") or "Possible concern"
        if issue.get("visual_evidence"):
            text += f": {issue['visual_evidence']}"
        claims.append(claim(text, "ai_generated", topic="potential_issue",
                            concern_level=issue.get("concern_level"), confidence=issue.get("confidence")))
    for text in analysis.get("immediate_actions") or []:
        claims.append(claim(text, "ai_generated", topic="recommendation"))
    for text in analysis.get("prevention_and_good_practice") or []:
        claims.append(claim(text, "ai_generated", topic="recommendation"))
    return claims


def build_guidance_claims(guidance: str) -> list[dict]:
    return [claim(guidance, "ai_generated", topic="guidance")] if guidance else []
