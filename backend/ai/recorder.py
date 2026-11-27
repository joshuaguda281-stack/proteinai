"""Run recorder. Stores metadata about each AI call (never prompts, answers or images).

Best-effort: a failure here is logged and never breaks the user's request.
"""
import logging
import uuid

from backend.core import db as database

logger = logging.getLogger("proteinai")


def record_run(*, run_id: uuid.UUID, capability_id: str, user_id, prompt_version, model_id, input_mode, usage,
               latency_ms: int, tools_used, passage_ids, validation, status: str, language: str = "en") -> None:
    try:
        import backend.models  # noqa: F401
        from backend.ai.models import AiRun

        usage = usage or {}
        with database.SessionLocal() as session:
            session.add(AiRun(
                id=run_id, capability_id=capability_id, user_id=user_id, prompt_version=prompt_version, model_id=model_id,
                input_mode=input_mode, input_tokens=usage.get("inputTokens"), output_tokens=usage.get("outputTokens"),
                latency_ms=latency_ms, retrieved_passage_ids=list(passage_ids or []), tools_used=list(tools_used or []),
                validation_result=validation or {}, status=status, language=language,
            ))
            session.commit()
    except Exception:  # noqa: BLE001 - recording must never break a request
        logger.warning("Could not record AI run for %s", capability_id, exc_info=True)
