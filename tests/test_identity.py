"""Planned PR 08: retain bearer identity/scopes without personal-record data."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg
from psycopg import sql
from fastapi import Request
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend-api"))
from app.application import Application
from app.data.identity_repository import IdentityRepository
from app.entities.identity import Actor, AuthorizationError, IdentityUnavailable
from app.identity import BearerIdentity


class IdentityTests(unittest.TestCase):
    def test_only_digest_reaches_repository_and_scope_is_immutable(self):
        repo = Mock()
        actor = Actor(uuid4(), {"operator"})
        repo.resolve_actor.return_value = actor
        credential = secrets.token_urlsafe(24)
        self.assertIs(BearerIdentity(repo).require(["bEaReR " + credential], "operator"), actor)
        repo.resolve_actor.assert_called_once_with(sha256(credential.encode()).hexdigest())
        self.assertIsInstance(actor.scopes, frozenset)

    def test_ambiguous_or_malformed_headers_never_query_identity(self):
        repo = Mock()
        identity = BearerIdentity(repo)
        for headers in ([], [""], ["Bearer"], ["Basic x"], ["Bearer a b"],
                        ["Bearer a", "Bearer b"], ["Bearer " + "x" * 257],
                        ["Bearer a,b"], ["Bearer \u00e9"]):
            with self.subTest(headers=headers):
                self.assertIsNone(identity.resolve(headers))
        repo.resolve_actor.assert_not_called()

    def test_missing_unknown_and_unscoped_credentials_fail_closed(self):
        repo = Mock()
        identity = BearerIdentity(repo)
        repo.resolve_actor.return_value = None
        with self.assertRaises(AuthorizationError) as error:
            identity.require(["Bearer " + secrets.token_urlsafe(24)], "operator")
        self.assertEqual(error.exception.status, 401)
        repo.resolve_actor.return_value = Actor(uuid4(), {"viewer"})
        with self.assertRaises(AuthorizationError) as error:
            identity.require(["Bearer " + secrets.token_urlsafe(24)], "operator")
        self.assertEqual(error.exception.status, 403)

    def test_repository_query_binds_digest_and_sanitizes_connection_and_commit_errors(self):
        repo = IdentityRepository("test")
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = []
        with patch.object(repo, "_connection") as connect:
            connect.return_value.__enter__.return_value = connection
            self.assertIsNone(repo.resolve_actor("a" * 64))
        query, params = connection.execute.call_args.args
        self.assertNotIn("a" * 64, query)
        self.assertEqual(params, ("a" * 64,))
        for phase in ("connect", "commit"):
            with self.subTest(phase=phase), patch("app.data.identity_repository.psycopg.connect") as connect:
                if phase == "connect":
                    connect.side_effect = psycopg.OperationalError("private internals")
                else:
                    connect.return_value.__exit__.side_effect = psycopg.OperationalError("private internals")
                with self.assertRaises(IdentityUnavailable) as error:
                    repo.resolve_actor("a" * 64)
                self.assertNotIn("private", str(error.exception))

    def test_removed_routes_and_openapi_and_auth_http_handoff(self):
        repo = Mock()
        app = Application(repository=Mock(), identity_repository=repo).app
        # Test-only route demonstrates Raymond's handoff; command routes are not
        # secured by this removal PR. Planned PR 17 owns that integration.
        @app.get("/test-operator")
        def operator(request: Request):
            actor = request.app.state.identity.require(request.headers.getlist("authorization"), "operator")
            return {"actor_id": str(actor.actor_id)}
        with TestClient(app) as client:
            repo.ensure_schema.assert_called_once()
            for path in ("/api/v1/personal-records", "/api/v1/personal-records/anything/sensitive"):
                self.assertEqual(client.get(path).status_code, 404)
            self.assertFalse(any("personal-records" in p for p in client.get("/api/openapi.json").json()["paths"]))
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
            response = client.get("/test-operator")
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers["www-authenticate"], "Bearer")
            headers = {"Authorization": "Bearer " + secrets.token_urlsafe(24)}
            repo.resolve_actor.return_value = Actor(uuid4(), {"viewer"})
            self.assertEqual(client.get("/test-operator", headers=headers).status_code, 403)
            actor = Actor(uuid4(), {"operator"})
            repo.resolve_actor.return_value = actor
            self.assertEqual(client.get("/test-operator", headers=headers).json(), {"actor_id": str(actor.actor_id)})
            repo.resolve_actor.side_effect = IdentityUnavailable()
            response = client.get("/test-operator", headers=headers)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["error"]["message"], "Authentication is temporarily unavailable.")


@unittest.skipUnless(os.getenv("IDENTITY_TEST_DATABASE_URL"), "Set IDENTITY_TEST_DATABASE_URL for isolated Postgres checks")
class PostgresIdentityTests(unittest.TestCase):
    def test_seed_free_upgrade_scope_revocation_and_legacy_credential_isolation(self):
        url = os.environ["IDENTITY_TEST_DATABASE_URL"]
        schema = "identity_" + uuid4().hex
        try:
            with psycopg.connect(url, autocommit=True) as conn:
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            @contextmanager
            def scoped():
                with psycopg.connect(url, row_factory=psycopg.rows.dict_row,
                                     options=f"-c search_path={schema}") as conn:
                    yield conn
            repo = IdentityRepository(url)
            with patch.object(repo, "_connection", scoped):
                repo.ensure_schema()
                repo.ensure_schema()
                with scoped() as conn:
                    self.assertEqual(conn.execute("SELECT count(*) AS n FROM auth_actors").fetchone()["n"], 0)
                    # Legacy credentials cannot authenticate against the new store.
                    conn.execute("CREATE TABLE demo_actors (credential_digest TEXT)")
                    conn.execute("INSERT INTO demo_actors VALUES (%s)", ("b" * 64,))
                self.assertIsNone(repo.resolve_actor("b" * 64))
                credential, actor_id = secrets.token_urlsafe(24), uuid4()
                digest = sha256(credential.encode()).hexdigest()
                with scoped() as conn:
                    conn.execute("INSERT INTO auth_actors VALUES (%s,%s)", (actor_id, digest))
                    conn.execute("INSERT INTO auth_actor_scopes VALUES (%s,'operator')", (actor_id,))
                identity = BearerIdentity(repo)
                self.assertEqual(identity.require(["Bearer " + credential], "operator").actor_id, actor_id)
                with scoped() as conn:
                    conn.execute("DELETE FROM auth_actor_scopes WHERE actor_id=%s", (actor_id,))
                with self.assertRaises(AuthorizationError) as error:
                    identity.require(["Bearer " + credential], "operator")
                self.assertEqual(error.exception.status, 403)
                with scoped() as conn:
                    conn.execute("DELETE FROM auth_actors WHERE actor_id=%s", (actor_id,))
                self.assertIsNone(identity.resolve(["Bearer " + credential]))
        finally:
            with psycopg.connect(url, autocommit=True) as conn:
                conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
