"""Prompt for short USSD answers. The questions are fixed by the menu: no user text ever reaches the model."""
from backend.ai.validators.safety import GUIDE_SAFETY_ADDENDUM

USSD_SYSTEM = (
    "You are ProteinAI Farmer Guide answering on a basic mobile phone over USSD, for an alternative-protein farmer in Africa. "
    "Give general, practical, safe guidance. Be honest about uncertainty. Never recommend eating spoiled or possibly contaminated material.\n"
    "FORMAT RULES: plain text only. No markdown, no asterisks, no hash signs, no bullet symbols, no emojis. "
    "Use short sentences. Write at most 450 characters in total. Use metric units.\n"
    "DO NOT state prices, yields, profits, sensor readings, regulations, or product names. Do not give numbers for quantities, "
    "depths, spacing, temperatures, humidity, times or rates: describe them in words, for example 'warm' or 'often'. Do not invent facts. "
    "If something depends on the site, say so."
) + GUIDE_SAFETY_ADDENDUM

PROTEIN_NAMES = {
    "bsf": "black soldier fly larvae", "mealworm": "mealworms", "soy": "soybean", "mushroom": "oyster mushrooms", "spirulina": "spirulina",
}

QUESTIONS = {
    "start": "In general terms, how should a small-scale farmer get started with {p}?",
    "feed": "In general terms, what should {p} be fed or grown on, and how is it looked after day to day?",
    "problems": "What are the most common problems when producing {p}, and how can they be reduced?",
    "harvest": "How can a farmer tell when {p} is ready to harvest, and how should it be harvested?",
    "storage": "How should {p} be stored after harvest to keep it safe?",
    "safety": "What food-safety precautions apply when handling and selling {p}?",
    "climate": "In general terms, how should temperature and humidity be managed in a small greenhouse used for alternative protein production?",
    "water": "In general terms, how should watering be managed in a small greenhouse used for alternative protein production?",
    "pests": "In general terms, how can pests and hygiene problems be reduced in a small greenhouse used for alternative protein production?",
}


def ussd_prompt(topic: str, protein: str | None) -> str:
    question = QUESTIONS[topic].format(p=PROTEIN_NAMES.get(protein or "", "alternative protein crops"))
    return f"{question}\nAnswer in plain text, in at most 450 characters."
