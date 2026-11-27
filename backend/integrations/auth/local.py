"""Development login: access tokens issued and verified by this app (see core/security.py)."""
from backend.core.security import decode_access_token
from backend.integrations.auth.base import Identity


class LocalAuthProvider:
    name = "local"

    def identity_from_token(self, token: str) -> Identity | None:
        claims = decode_access_token(token)
        if not claims or claims.get("prov") != self.name:
            return None
        return Identity(provider=self.name, subject=str(claims["sub"]))


# A Cognito provider will implement the same interface: verify the Cognito-issued JWT against the user pool's
# public keys, then return Identity(provider="cognito", subject=<sub>, email=<email>, groups=<cognito:groups>).
