"""ProteinAI API application.

The code that used to live here has moved into packages:
  core/          configuration, validation, security
  integrations/  Amazon Bedrock
  ai/            prompts, image handling, normalisation, capabilities
  api/           routers

This module builds the app and re-exports the names existing tests and scripts import.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api import legacy, ussd
from backend.api import v1
from backend.core import config
from backend.core.config import CORS_ORIGINS, FRONTEND_DIST
from backend.core.errors import install_error_handlers
from backend.core.security import check_security_config

# Re-exports for backward compatibility (tests, scripts).
from fastapi import HTTPException  # noqa: F401
from backend.ai.prompts.vision import (  # noqa: F401
    IMAGE_AND_TEXT_ADDENDUM,
    TEXT_ONLY_ADDENDUM,
    VISION_SYSTEM,
    build_analysis_prompt,
)
from backend.core.config import AWS_REGION, BEDROCK_MODEL_ID  # noqa: F401
from backend.core.validation import (  # noqa: F401
    MAX_CONTEXT_CHARS,
    MAX_DESCRIPTION_CHARS,
    MAX_QUESTION_CHARS,
    MIN_DESCRIPTION_CHARS,
    resolve_input_mode,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("proteinai")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    check_security_config()  # stops start-up if a production deployment has no signing key
    if config.AUTO_MIGRATE:
        try:
            from backend.core import db as database
            from backend.core.migrate import upgrade_to_head
            from backend.seeds.reference import seed_reference_data

            upgrade_to_head(str(database.engine.url.render_as_string(hide_password=False)))
            with database.SessionLocal() as session:
                added = seed_reference_data(session)
            logger.info("Database ready. Seeded: %s", added)
        except Exception:  # noqa: BLE001
            logger.exception("Database set-up failed. Image analysis and the Farmer Guide still work; accounts and farms will not.")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="ProteinAI API",
        description="AI-assisted alternative protein identification, visual quality screening and farmer guidance.",
        version="0.2.0",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(legacy.router, prefix="/api")
    app.include_router(legacy.router, prefix="/api/v1", include_in_schema=False)
    app.include_router(v1.router, prefix="/api/v1")
    app.include_router(ussd.router, prefix="/api")

    if (FRONTEND_DIST / "index.html").exists():

        @app.get("/", include_in_schema=False)
        def serve_frontend():
            return FileResponse(FRONTEND_DIST / "index.html")

        if (FRONTEND_DIST / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")
    else:
        logger.warning("frontend/dist not found: serving the API only")

    return app


app = create_app()
