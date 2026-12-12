"""Bound PostgreSQL identity lookup; no demo actors or credentials are seeded."""
from contextlib import contextmanager
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.entities.identity import Actor, IdentityUnavailable


class IdentityRepository:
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
