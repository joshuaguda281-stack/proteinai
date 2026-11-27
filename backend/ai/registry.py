"""Capability registry. A capability is a registered unit of intelligence (architecture.md section 4.4)."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Capability:
    id: str
    description: str
    prompt_version: str
    allow_anonymous: bool = True
    policies: tuple[str, ...] = field(default_factory=tuple)


_REGISTRY: dict[str, Capability] = {}


def register(capability: Capability) -> Capability:
    if capability.id in _REGISTRY:
        raise ValueError(f"Capability already registered: {capability.id}")
    _REGISTRY[capability.id] = capability
    return capability


def get(capability_id: str) -> Capability:
    try:
        return _REGISTRY[capability_id]
    except KeyError:
        raise KeyError(f"Unknown capability: {capability_id}") from None


def all_capabilities() -> list[Capability]:
    return sorted(_REGISTRY.values(), key=lambda c: c.id)


# The two capabilities that exist today. Their behaviour is unchanged from before Phase 1.
PROTEIN_IDENTIFY = register(Capability(
    id="protein.identify",
    description="Identify an alternative protein and screen for visible concerns from an image, a description, or both.",
    prompt_version="vision@1",
    policies=("no_diagnosis", "regulated_content_blocked"),
))
GUIDE_ANSWER = register(Capability(
    id="guide.answer",
    description="Practical production guidance for African alternative-protein farmers.",
    prompt_version="guide@1",
    policies=("regulated_content_blocked",),
))

CONSUMER_NUTRITION = register(Capability(
    id="consumer.nutrition",
    description="Approximate nutrition, amino-acid notes and benefits for a protein source, clearly labelled as an estimate.",
    prompt_version="nutrition@1",
    policies=("no_health_claims", "estimate_labelled"),
))
CONSUMER_RECIPE = register(Capability(
    id="consumer.recipe",
    description="A simple, safe recipe for a protein source, with allergen and food-safety notes.",
    prompt_version="recipe@1",
    policies=("no_health_claims", "safety_notes_required"),
))

FARMER_PLAN = register(Capability(
    id="farmer.plan",
    description="Suggest priorities and considerations for dividing a farm between enterprises. A calculator sets the areas.",
    prompt_version="plan@1",
    policies=("no_invented_numbers", "regulated_content_blocked"),
))
FARMER_COST = register(Capability(
    id="farmer.cost",
    description="Explain a cost and profit calculation using only the numbers the calculator produced.",
    prompt_version="cost@1",
    policies=("no_invented_numbers",),
))
KNOWLEDGE_PROFILE = register(Capability(
    id="knowledge.profile",
    description="A field-guide profile of a protein source: varieties, climate, soils or substrate, and advice for a location. From model knowledge, not live web data.",
    prompt_version="profile@2",
    policies=("regulated_content_blocked", "no_invented_varieties"),
))
USSD_GUIDE = register(Capability(
    id="ussd.guide",
    description="Short plain-text guidance for basic phones over USSD. Questions are fixed by the menu. General knowledge, no prices or readings.",
    prompt_version="ussd@1",
    policies=("regulated_content_blocked", "no_invented_data"),
))
KNOWLEDGE_NUTRITION = register(Capability(
    id="knowledge.nutrition",
    description="Approximate protein content, nutrients, modest benefits, cooking methods and when to see a health worker, for any named food. Labelled as an AI estimate, not health advice.",
    prompt_version="nutrition-health@1",
    policies=("no_health_claims", "estimate_labelled", "not_medical_advice"),
))
