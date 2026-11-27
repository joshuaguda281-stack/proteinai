import os

from backend.integrations.auth.base import AuthProvider, Identity  # noqa: F401
from backend.integrations.auth.local import LocalAuthProvider


def get_auth_provider() -> AuthProvider:
    name = os.getenv("AUTH_PROVIDER", "local")
    if name == "local":
        return LocalAuthProvider()
    raise RuntimeError(f"Unknown AUTH_PROVIDER '{name}'. Only 'local' exists until Cognito is added.")
