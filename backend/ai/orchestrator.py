"""The AI orchestrator.

Phase 1 scope: look up the capability, run it, add the common response envelope (run id, claims, evidence, flags),
and record the run. Routing of free-text questions, context assembly, tools and retrieval arrive in Phase 2.
"""
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from fastapi import HTTPException

from backend.ai import registry
from backend.ai.provenance import evidence as make_evidence
from backend.ai.recorder import record_run
from backend.core.config import BEDROCK_MODEL_ID

logger = logging.getLogger("proteinai")


@dataclass
class CapabilityResult:
    payload: dict
    claims: list = field(default_factory=list)
    flags: list = field(default_factory=list)
    input_mode: str | None = None
    usage: dict | None = None
    tools_used: list = field(default_factory=list)
    passage_ids: list = field(default_factory=list)
    validation: dict = field(default_factory=dict)


async def execute(capability_id: str, *, user_id, handler: Callable[[], Awaitable[CapabilityResult]]) -> dict:
    capability = registry.get(capability_id)
    run_id = uuid.uuid4()
    started = time.perf_counter()
    status, result = "ok", None
    try:
        result = await handler()
        return {
            **result.payload,
            "run_id": str(run_id),
            "capability": capability.id,
            "claims": result.claims,
            "evidence": make_evidence(result.passage_ids),
            "flags": result.flags,
        }
    except HTTPException as exc:
        status = "refused" if 400 <= exc.status_code < 500 else "error"
        raise
    except Exception:
        status = "error"
        raise
    finally:
        record_run(
            run_id=run_id, capability_id=capability.id, user_id=user_id, prompt_version=capability.prompt_version,
            model_id=BEDROCK_MODEL_ID, input_mode=getattr(result, "input_mode", None), usage=getattr(result, "usage", None),
            latency_ms=int((time.perf_counter() - started) * 1000), tools_used=getattr(result, "tools_used", []),
            passage_ids=getattr(result, "passage_ids", []), validation=getattr(result, "validation", {}), status=status,
        )
