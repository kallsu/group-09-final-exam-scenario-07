"""Bound PostgreSQL identity lookup; no demo actors or credentials are seeded."""
from contextlib import contextmanager
import os
import re
from pathlib import Path
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.rows import dict_row

from app.entities.identity import Actor, IdentityUnavailable


class IdentityRepository:
    OPERATOR_ACTOR_ID = uuid5(NAMESPACE_URL, "s07/generated-operator")

    def __init__(self, url=None):
        self.url = url or os.getenv("DATABASE_URL")

    @contextmanager
    def _connection(self):
        if not self.url:
            raise IdentityUnavailable()
        try:
            with psycopg.connect(self.url, row_factory=dict_row, connect_timeout=5,
                                 options="-c statement_timeout=3000 -c lock_timeout=1000") as conn:
                yield conn
        except psycopg.Error:
            raise IdentityUnavailable() from None

    def ensure_schema(self):
        roots = (Path(__file__).resolve().parents[2], Path(__file__).resolve().parents[3])
        path = next(root / "database/auth.sql" for root in roots
                    if (root / "database/auth.sql").is_file())
        with self._connection() as conn:
            conn.execute(path.read_text(encoding="utf-8"))

    def resolve_actor(self, credential_digest):
        with self._connection() as conn:
            rows = conn.execute("""SELECT a.actor_id, s.scope
                FROM auth_actors a LEFT JOIN auth_actor_scopes s USING (actor_id)
                WHERE a.credential_digest=%s""", (credential_digest,)).fetchall()
        if not rows:
            return None
        return Actor(rows[0]["actor_id"], frozenset(row["scope"] for row in rows if row["scope"] is not None))

    def provision_operator(self, path=None):
        """Provision the generated file's digest; never silently restore revoked scopes.

        Repeated startup updates only this actor's digest (rotation). Only a newly
        created actor gets the initial operator grant. Other actors are untouched.
        """
        try:
            path = Path(path or os.getenv("OPERATOR_TOKEN_FILE", "/run/s07-secrets/operator_token"))
            token = path.read_text(encoding="ascii").strip()
            if re.fullmatch(r"[a-f0-9]{64}", token) is None:
                raise ValueError()
            digest = sha256(token.encode("ascii")).hexdigest()
        except (OSError, UnicodeError, ValueError):
            raise IdentityUnavailable() from None
        with self._connection() as conn:
            created = conn.execute("""INSERT INTO auth_actors (actor_id,credential_digest)
                VALUES (%s,%s) ON CONFLICT (actor_id) DO NOTHING RETURNING actor_id""",
                (self.OPERATOR_ACTOR_ID, digest)).fetchone()
            if created:
                conn.execute("INSERT INTO auth_actor_scopes (actor_id,scope) VALUES (%s,'operator')",
                             (self.OPERATOR_ACTOR_ID,))
            else:
                conn.execute("UPDATE auth_actors SET credential_digest=%s WHERE actor_id=%s",
                             (digest, self.OPERATOR_ACTOR_ID))
