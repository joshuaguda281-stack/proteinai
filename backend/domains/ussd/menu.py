"""USSD menu engine.

A screen is a short string such as "main", "crop", "crop:bsf" or "ans:crop:bsf:start". Each session keeps a stack of screens, so
"0" goes back and "00" returns to the main menu. Nothing here makes up data: prices, costs, farm progress and greenhouse
readings have no source yet, so those screens say so. Guidance comes from `ask`, which is the existing Bedrock integration.
"""
import re
from dataclasses import dataclass
from typing import Awaitable, Callable
from backend.core import config
from backend.domains.ussd.guidance import GuidanceLimited, GuidanceUnavailable
from backend.domains.ussd.session import UssdSession

TITLE = "PROTEINAI FARMER SERVICES"
PROTEINS = [("Black soldier fly", "bsf"), ("Mealworms", "mealworm"), ("Soybean", "soy"), ("Mushrooms", "mushroom"), ("Spirulina", "spirulina")]
TOPICS = {
    "crop": [("Getting started", "start"), ("Feeding", "feed"), ("Common problems", "problems")],
    "harvest": [("Harvest signs", "harvest"), ("Storage", "storage"), ("Food safety", "safety")],
    "greenhouse": [("Temperature and humidity", "climate"), ("Watering", "water"), ("Pests and hygiene", "pests")],
}
AREA_TITLES = {"crop": "Crop guidance", "harvest": "Harvest and storage", "greenhouse": "Greenhouse advice"}
MAIN = [("Crop guidance", "crop"), ("Market prices", "info:prices"), ("Production costs", "info:costs"),
        ("Farm progress", "info:progress"), ("Greenhouse advice", "greenhouse"), ("Harvest and storage", "harvest")]
INFO = {
    "prices": "Market prices have not been provided yet. We do not guess prices. Ask your local market or county office.",
    "costs": "Production cost data has not been provided yet. Your own costs can be worked out in the ProteinAI web app under Farm plans.",
    "progress": "Farm progress records have not been provided yet. Progress tracking is not available on USSD.",
    "readings": "No greenhouse sensor readings have been provided yet. We do not estimate readings.",
    "unavailable": "Guidance is not available right now. Please try again in a few minutes.",
    "limited": "You have reached the guidance limit for now. Please try again later.",
}
GOODBYE = "Thank you for using ProteinAI. Goodbye."
INPUT = re.compile(r"^\d{1,2}$")


@dataclass
class Reply:
    kind: str  # "CON" continues the session, "END" closes it
    body: str

    def render(self) -> str:
        return f"{self.kind} {self.body}"


Ask = Callable[[str, str | None], Awaitable[str]]  # (topic, protein) -> guidance text


def _numbered(items) -> str:
    return "\n".join(f"{i}. {name}" for i, name in enumerate(items, 1))


def options(screen: str) -> dict[str, str]:
    """Which input leads to which screen."""
    parts = screen.split(":")
    if screen == "main":
        return {str(i): target for i, (_, target) in enumerate(MAIN, 1)}
    if screen in ("crop", "harvest"):
        return {str(i): f"{screen}:{slug}" for i, (_, slug) in enumerate(PROTEINS, 1)}
    if screen == "greenhouse":
        found = {str(i): f"ans:greenhouse:-:{slug}" for i, (_, slug) in enumerate(TOPICS["greenhouse"], 1)}
        found["4"] = "info:readings"
        return found
    if len(parts) == 2 and parts[0] in ("crop", "harvest"):
        return {str(i): f"ans:{parts[0]}:{parts[1]}:{slug}" for i, (_, slug) in enumerate(TOPICS[parts[0]], 1)}
    return {}


def paginate(text: str, size: int) -> list[str]:
    """Split on word boundaries into pages of at most `size` characters."""
    pages, current = [], ""
    for word in text.split():
        word = word[:size]
        if current and len(current) + 1 + len(word) > size:
            pages.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return pages + [current] if current else pages or [""]


def _page_size() -> int:
    return max(40, config.USSD_MAX_CHARS - len("CON ") - len("1/5 ") - len("\n1. More\n0. Back\n00. Menu"))


def _render(screen: str, page: int, pages: list[str]) -> Reply:
    parts = screen.split(":")
    if screen == "main":
        return Reply("CON", f"{TITLE}\n{_numbered(n for n, _ in MAIN)}\n0. Exit")
    if parts[0] in ("ans", "info"):
        total = len(pages)
        label = f"{page + 1}/{total} " if total > 1 else ""
        more = "\n1. More" if page + 1 < total else ""
        return Reply("CON", f"{label}{pages[page]}{more}\n0. Back\n00. Menu")
    if screen in ("crop", "harvest"):
        return Reply("CON", f"{AREA_TITLES[screen]}\n{_numbered(n for n, _ in PROTEINS)}\n0. Back")
    if screen == "greenhouse":
        names = [n for n, _ in TOPICS["greenhouse"]] + ["My greenhouse readings"]
        return Reply("CON", f"{AREA_TITLES[screen]}\n{_numbered(names)}\n0. Back")
    protein = next(n for n, slug in PROTEINS if slug == parts[1])
    return Reply("CON", f"{protein}\n{_numbered(n for n, _ in TOPICS[parts[0]])}\n0. Back")


def _fit(reply: Reply) -> Reply:
    """Last line of defence: never send more than the network allows."""
    limit = config.USSD_MAX_CHARS
    if len(reply.render()) <= limit:
        return reply
    return Reply(reply.kind, reply.body[: limit - len(reply.kind) - 1].rstrip())


def _with_prefix(prefixes: tuple[str, ...], reply: Reply) -> Reply:
    """Put a short notice before a screen. The first notice that still fits is used, otherwise none."""
    for text in prefixes:
        candidate = Reply(reply.kind, f"{text}{reply.body}")
        if len(candidate.render()) <= config.USSD_MAX_CHARS:
            return candidate
    return reply


INVALID = ("Invalid choice.\n", "Invalid\n")
EXPIRED = ("Session expired.\n", "Expired\n")
RESTARTED = ("Session restarted.\n", "Reset\n")


def main_screen(notice: tuple[str, ...] = ()) -> Reply:
    return _with_prefix(notice, _render("main", 0, []))


def _show(session: UssdSession, notice: tuple[str, ...] = ()) -> Reply:
    reply = _render(session.stack[-1], session.page, session.pages)
    return _fit(_with_prefix(notice, reply) if notice else reply)


async def _enter(session: UssdSession, target: str, ask: Ask) -> None:
    """Move to a screen. Guidance screens call the AI. A failure becomes an honest message screen, never invented text."""
    parts = target.split(":")
    session.page, session.pages = 0, []
    if parts[0] == "info":
        session.stack.append(target)
        session.pages = paginate(INFO[parts[1]], _page_size())
    elif parts[0] == "ans":
        _, _, protein, topic = parts
        try:
            text = await ask(topic, None if protein == "-" else protein)
            session.stack.append(target)
            session.pages = paginate(text, _page_size())
        except (GuidanceLimited, GuidanceUnavailable) as exc:
            name = "limited" if isinstance(exc, GuidanceLimited) else "unavailable"
            session.stack.append(f"info:{name}")
            session.pages = paginate(INFO[name], _page_size())
    else:
        session.stack.append(target)


async def step(session: UssdSession, raw: str, ask: Ask) -> Reply:
    """Apply one input to the session and return the next screen."""
    screen, entered = session.stack[-1], raw.strip()
    reading = screen.split(":")[0] in ("ans", "info")
    if not INPUT.match(entered):
        return _show(session, INVALID)
    if entered == "0":
        if screen == "main":
            return Reply("END", GOODBYE)
        session.stack.pop()
        session.page, session.pages = 0, []
    elif entered == "00" and screen != "main":
        session.stack[:] = ["main"]
        session.page, session.pages = 0, []
    elif reading and entered == "1" and session.page + 1 < len(session.pages):
        session.page += 1
    elif entered in options(screen):
        await _enter(session, options(screen)[entered], ask)
    else:
        return _show(session, INVALID)
    return _show(session)
