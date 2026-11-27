"""Run database migrations from code (start-up) and from the CLI."""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from backend.core import config

logger = logging.getLogger("proteinai")
ROOT = Path(__file__).resolve().parent.parent.parent


def alembic_config(url: str | None = None) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or config.DATABASE_URL)
    return cfg


def upgrade_to_head(url: str | None = None) -> None:
    command.upgrade(alembic_config(url), "head")
