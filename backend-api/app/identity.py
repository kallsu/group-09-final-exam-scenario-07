"""Parse bearer credentials and resolve only their SHA-256 digest."""
from hashlib import sha256
import re

from app.entities.identity import AuthorizationError


BEARER = re.compile(r"[A-Za-z0-9._~+/-]+=*", re.ASCII)


class BearerIdentity:
    def __init__(self, repository):
        self.repository = repository

    def resolve(self, authorization_headers):
        if len(authorization_headers) != 1:
            return None
        parts = authorization_headers[0].split()
        if (len(parts) != 2 or parts[0].lower() != "bearer" or len(parts[1]) > 256
                or BEARER.fullmatch(parts[1]) is None):
            return None
        return self.repository.resolve_actor(sha256(parts[1].encode("utf-8")).hexdigest())

    def require(self, authorization_headers, scope):
        """Resolve afresh on each request; caller-supplied roles grant nothing."""
        actor = self.resolve(authorization_headers)
        if actor is None:
            raise AuthorizationError(401)
        if scope not in actor.scopes:
            raise AuthorizationError(403)
        return actor
