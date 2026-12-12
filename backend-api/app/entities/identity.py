"""Identity and named scopes, independent of the removed personal records."""
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Actor:
    actor_id: UUID
    scopes: frozenset[str] = frozenset()

    def __post_init__(self):
        object.__setattr__(self, "scopes", frozenset(self.scopes))


class IdentityUnavailable(Exception):
    def __init__(self):
        super().__init__("Authentication is temporarily unavailable.")


class AuthorizationError(Exception):
    def __init__(self, status):
        self.status = status
        self.code = "unauthenticated" if status == 401 else "forbidden"
        self.message = "Bearer identity is required." if status == 401 else "Required scope is missing."
        super().__init__(self.message)
