"""The authentication boundary.

Route code only ever sees "the current user". Which provider proved who they are is hidden here, so Amazon Cognito
can replace the local provider later without touching any route.
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Identity:
    provider: str  # "local" now, "cognito" later
    subject: str  # the provider's id for the user (maps to users.auth_subject)
    email: str | None = None
    groups: tuple[str, ...] = ()  # provider groups, mapped to app roles by the provider


class AuthProvider(Protocol):
    name: str

    def identity_from_token(self, token: str) -> Identity | None:
        """Verify a bearer token. Return the identity, or None if it is invalid or expired."""
