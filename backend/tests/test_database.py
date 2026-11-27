"""Migrations, schema constraints, SQLite settings, error format and layering."""
import ast
import uuid
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

import backend.models  # noqa: F401
from backend.core import db as database
from backend.core.migrate import alembic_config, upgrade_to_head
from backend.domains.catalogue.models import ProteinSource
from backend.domains.identity.models import Farm, User

BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture
def migrated_url(tmp_path):
    url = f"sqlite:///{tmp_path}/migrated.db"
    upgrade_to_head(url)
    return url


def test_migrations_build_exactly_the_schema_the_models_describe(migrated_url):
    engine = database.make_engine(migrated_url)
    assert set(inspect(engine).get_table_names()) == set(database.Base.metadata.tables) | {"alembic_version"}
    with engine.connect() as conn:
        head = ScriptDirectory.from_config(alembic_config(migrated_url)).get_current_head()
        assert conn.execute(text("select version_num from alembic_version")).scalar() == head
        diff = compare_metadata(MigrationContext.configure(conn), database.Base.metadata)
    assert diff == [], f"models and migrations have drifted: {diff}"


def test_migrations_are_repeatable(migrated_url):
    upgrade_to_head(migrated_url)  # a second run changes nothing and does not fail


def test_sqlite_connections_enforce_foreign_keys_and_use_wal(tmp_path):
    engine = database.make_engine(f"sqlite:///{tmp_path}/pragmas.db")
    with engine.connect() as conn:
        assert conn.execute(text("pragma foreign_keys")).scalar() == 1
        assert conn.execute(text("pragma journal_mode")).scalar() == "wal"
        assert conn.execute(text("pragma busy_timeout")).scalar() == 5000


def test_foreign_keys_are_enforced():
    with database.SessionLocal() as s:
        s.add(Farm(farmer_profile_id=uuid.uuid4(), name="orphan"))
        with pytest.raises(IntegrityError):
            s.commit()


@pytest.mark.parametrize("field,value", [("provenance", "definitely_true"), ("status", "published"), ("category", "meat")])
def test_check_constraints_reject_bad_values_in_the_database_itself(field, value):
    kwargs = dict(slug=f"x-{uuid.uuid4().hex[:6]}", category="insect", common_name="X", provenance="ai_generated", status="draft")
    kwargs[field] = value
    with database.SessionLocal() as s:
        s.add(ProteinSource(**kwargs))
        with pytest.raises(IntegrityError):
            s.commit()


def test_roles_are_constrained_in_the_database():
    with database.SessionLocal() as s:
        s.add(User(auth_subject="x", display_name="X", role="superuser"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_every_content_table_uses_the_six_trust_labels():
    labels = set(database.PROVENANCE_VALUES)
    assert labels == {"verified", "image_observation", "user_submitted", "computed", "ai_generated", "demo"}
    for table in database.Base.metadata.tables.values():
        if "provenance" in table.c:
            checks = " ".join(str(c.sqltext) for c in table.constraints if c.__class__.__name__ == "CheckConstraint")
            assert all(label in checks for label in labels), table.name


# ---------- error format ----------

def test_errors_keep_detail_and_add_a_structured_error(app_client):
    r = app_client.get("/api/v1/auth/me")
    body = r.json()
    assert r.status_code == 401 and isinstance(body["detail"], str)
    assert body["error"] == {"code": "unauthorized", "message": body["detail"]}


def test_validation_errors_keep_the_list_detail_and_add_field_messages(app_client):
    r = app_client.post("/api/v1/auth/register", json={"email": "bad"})
    body = r.json()
    assert r.status_code == 422 and isinstance(body["detail"], list)
    assert body["error"]["code"] == "validation_error" and body["error"]["details"]


def test_not_found_has_the_same_shape(app_client):
    assert app_client.get("/api/v1/proteins/none").json()["error"]["code"] == "not_found"


# ---------- layering (architecture.md section 6) ----------

def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
    return found


def test_domains_and_core_do_not_import_the_api_layer():
    for folder in ("domains", "core", "ai", "integrations"):
        for path in (BACKEND / folder).rglob("*.py"):
            bad = {i for i in _imports(path) if i.startswith("backend.api")}
            assert not bad, f"{path.relative_to(BACKEND)} imports the API layer: {bad}"


def test_domains_do_not_import_each_others_models_except_through_foreign_keys():
    """Domains may share ids, not code. Only these cross-domain imports are allowed so far."""
    allowed = {
        ("production", "catalogue"),  # shares the category and status vocabularies
        ("catalogue", "knowledge"),  # a nutrition record cites a source
    }
    for path in (BACKEND / "domains").rglob("*.py"):
        own = path.relative_to(BACKEND / "domains").parts[0]
        for module in _imports(path):
            if module.startswith("backend.domains."):
                other = module.split(".")[2]
                if other != own:
                    assert (own, other) in allowed, f"{path.relative_to(BACKEND)} imports from domain '{other}'"
