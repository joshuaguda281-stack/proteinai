"""Admin commands.  Usage:  python -m backend.cli <command>

  init-db                          apply migrations and load reference data
  create-user --email E --role R   create a reviewer or admin (these roles cannot self-register)
                                   the password is read from the PROTEINAI_PASSWORD variable or prompted for
"""
import argparse
import getpass
import os
import sys
import uuid

from sqlalchemy import select


def init_db() -> None:
    from backend.core import db as database
    from backend.core.migrate import upgrade_to_head
    from backend.seeds.reference import seed_reference_data

    upgrade_to_head(database.engine.url.render_as_string(hide_password=False))
    with database.SessionLocal() as session:
        print("Reference data added:", seed_reference_data(session))


def create_user(email: str, role: str, display_name: str) -> None:
    from backend.core import db as database
    from backend.core.security import hash_password, password_problems
    import backend.models  # noqa: F401
    from backend.domains.identity.models import User
    from backend.domains.identity.service import audit, normalise_email

    email = normalise_email(email)
    password = os.environ.get("PROTEINAI_PASSWORD") or getpass.getpass("Password: ")
    problems = password_problems(password, email)
    if problems:
        sys.exit("Password rejected: " + " ".join(problems))
    with database.SessionLocal() as session:
        if session.scalar(select(User.id).where(User.email == email)):
            sys.exit("A user with that email already exists.")
        uid = uuid.uuid4()
        session.add(User(id=uid, auth_provider="local", auth_subject=str(uid), email=email,
                         password_hash=hash_password(password), display_name=display_name, role=role, country_code="KE"))
        audit(session, "user.created_by_cli", entity_type="user", entity_id=uid, detail={"role": role})
        session.commit()
    print(f"Created {role} {email}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m backend.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    cu = sub.add_parser("create-user")
    cu.add_argument("--email", required=True)
    cu.add_argument("--role", required=True, choices=["reviewer", "admin"])
    cu.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    if args.command == "init-db":
        init_db()
    else:
        create_user(args.email, args.role, args.name)


if __name__ == "__main__":
    main()
