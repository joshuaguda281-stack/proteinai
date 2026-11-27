from alembic import context
from sqlalchemy import engine_from_config, pool

import backend.models  # noqa: F401  (registers all tables)
from backend.core import config as app_config
from backend.core.db import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    # An explicit URL (tests, CLI) wins over the configured one.
    return config.get_main_option("sqlalchemy.url") or app_config.DATABASE_URL


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = _url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        # Foreign keys are deliberately left off here: SQLite batch migrations rebuild tables,
        # and rebuilding a referenced table fails while foreign keys are enforced.
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
