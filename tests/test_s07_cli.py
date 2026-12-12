"""T05: s07 CLI injection and run-scoped reset (D-018, D-502). No broker or database needed."""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from s07 import cli  # noqa: E402

RUN = "s07-0123456789abcdef"


class FixtureResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = cli.load_scenario()

    def test_case_and_fixture_ids_resolve_in_any_spelling(self):
        for ref in ("C20", "c20", "S07-C20", "X20", "s07-x20"):
            self.assertEqual([f["id"] for f in cli.resolve_fixtures(ref, self.scenario)], ["S07-X20"], ref)

    def test_unknown_reference_is_a_clean_error(self):
        with self.assertRaises(cli.CliError):
            cli.resolve_fixtures("C99", self.scenario)


class BuildMessageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = cli.load_scenario()

    def fixture(self, ref):
        return cli.resolve_fixtures(ref, self.scenario)[0]

    def test_topic_follows_the_spec_namespace(self):
        topic, _ = cli.build_message(self.fixture("X20"), RUN)
        self.assertEqual(topic, f"128-354/s07/{RUN}/telemetry/SHOP-01")

    def test_event_and_device_ids_preserved_run_id_set_to_live_run(self):
        fixture = self.fixture("X20")
        _, payload = cli.build_message(fixture, RUN)
        self.assertEqual(payload["event_id"], "s07-trace-01")
        self.assertEqual(payload["device_id"], "SHOP-01")
        self.assertEqual(payload["run_id"], RUN)
        self.assertEqual(fixture["payload"]["run_id"], "synthetic-run-01", "fixture must not be mutated")
        for key in fixture["payload"]:
            if key != "run_id":
                self.assertEqual(payload[key], fixture["payload"][key], key)

    def test_fresh_event_id_keeps_prefix_and_stays_safe(self):
        _, a = cli.build_message(self.fixture("X20"), RUN, fresh_event_id=True)
        _, b = cli.build_message(self.fixture("X20"), RUN, fresh_event_id=True)
        self.assertTrue(a["event_id"].startswith("s07-trace-01-"))
        self.assertNotEqual(a["event_id"], b["event_id"])
        self.assertRegex(a["event_id"], cli.SAFE_ID)

    def test_invalid_and_recovery_fixtures_are_injectable(self):
        for ref in ("X21", "X23", "X24", "X25", "X26"):
            topic, _ = cli.build_message(self.fixture(ref), RUN)
            self.assertIn("/telemetry/", topic, ref)

    def test_commands_must_use_the_operator_api(self):
        with self.assertRaisesRegex(cli.CliError, "operator API"):
            cli.build_message(self.fixture("X22"), RUN)

    def test_stopwatch_fixtures_are_not_mqtt_messages(self):
        with self.assertRaises(cli.CliError):
            cli.build_message(self.fixture("X30"), RUN)

    def test_unsafe_run_id_rejected(self):
        for bad in ("", "a/b", "#", "x" * 65, "run id"):
            with self.assertRaises(cli.CliError, msg=bad):
                cli.build_message(self.fixture("X20"), bad)

    def test_x24_recovery_uses_fixed_fresh_id_and_timestamp(self):
        fixture = self.fixture("X24")
        _, payload = cli.recovery_message(fixture, RUN)
        self.assertEqual(payload["event_id"], "s07-failure-02-fresh")
        self.assertEqual(payload["timestamp"], "2026-11-25T12:24:01Z")
        self.assertEqual(payload["run_id"], RUN)
        self.assertEqual(fixture["payload"]["event_id"], "s07-failure-02")
        with self.assertRaises(cli.CliError):
            cli.recovery_message(self.fixture("X20"), RUN)


class FixtureAdapterTests(unittest.TestCase):
    """D-503: X06, X07 and X08 state rule inputs; inject sends the standard envelope."""

    COMMON = {"run_id": RUN, "device_id": "SHOP-01"}

    @classmethod
    def setUpClass(cls):
        cls.scenario = cli.load_scenario()

    def fixture(self, ref, **changes):
        fixture = cli.resolve_fixtures(ref, self.scenario)[0]
        return {**fixture, "payload": {**fixture["payload"], **changes}}

    def test_rule_fixtures_become_the_standard_envelope(self):
        expected = {
            "X06": {"event_id": "s07-rule-06", "timestamp": "2026-11-25T12:06:00Z",
                    "sensor_field": "product_code", "value": "P-01", "unit": "code"},
            "X07": {"event_id": "s07-rule-07", "timestamp": "2026-11-25T12:07:00Z",
                    "sensor_field": "shelf_weight", "value": 450, "unit": "g"},
            "X08": {"event_id": "s07-rule-08", "timestamp": "2026-11-25T12:08:00Z",
                    "sensor_field": "customer_count", "value": 10, "unit": "persons"},
        }
        for ref, fields in expected.items():
            with self.subTest(ref=ref):
                _, payload = cli.build_message(self.fixture(ref), RUN)
                self.assertEqual(payload, {**self.COMMON, **fields})

    def test_converted_fixtures_pass_the_ingestion_validator(self):
        with mock.patch.object(sys, "path", [str(ROOT / "ingestion"), *sys.path]):
            from event_transformer import EventTransformer
        for ref in ("X06", "X07", "X08"):
            with self.subTest(ref=ref):
                _, payload = cli.build_message(self.fixture(ref), RUN)
                EventTransformer().validate(payload)

    def test_fixture_rule_that_differs_from_ours_is_refused(self):
        for ref, change in (("X06", {"catalogue_codes": ["P-02"]}), ("X06", {"catalogue_codes": "P-01"}),
                            ("X07", {"threshold_g": 600}), ("X07", {"threshold_g": None}),
                            ("X08", {"limit_persons": 9})):
            with self.subTest(ref=ref, change=change):
                with self.assertRaisesRegex(cli.CliError, next(iter(change))):
                    cli.build_message(self.fixture(ref, **change), RUN)

    def test_missing_rule_input_is_refused(self):
        fixture = self.fixture("X07")
        del fixture["payload"]["threshold_g"]
        with self.assertRaisesRegex(cli.CliError, "threshold_g"):
            cli.build_message(fixture, RUN)

    def test_converting_does_not_mutate_the_fixture(self):
        fixture = self.fixture("X07")
        before = dict(fixture["payload"])
        cli.to_envelope(fixture["payload"])
        self.assertEqual(fixture["payload"], before)

    def test_standard_and_token_fixtures_are_not_converted(self):
        for ref in ("X01", "X02", "X03", "X04", "X20", "X21", "X25", "X05"):
            with self.subTest(ref=ref):
                payload = self.fixture(ref)["payload"]
                self.assertEqual(cli.to_envelope(payload), payload)

    def test_x09_uses_token_age_to_create_a_standard_envelope(self):
        payload = self.fixture("X09")["payload"]
        now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
        envelope = cli.to_envelope(payload, now=now)
        self.assertEqual(envelope, {"event_id": payload["event_id"], "device_id": payload["device_id"],
                                   "run_id": payload["run_id"], "timestamp": "2026-12-11T07:00:00Z",
                                   "sensor_field": "feature_token", "value": payload["feature_token"],
                                   "unit": "token", "collection_allowed": True})
        self.assertIn("token_age_h", payload)
        _, message = cli.build_message(self.fixture("X09"), RUN)
        age = datetime.now(timezone.utc) - datetime.fromisoformat(message["timestamp"])
        self.assertLess(abs(age - timedelta(hours=25)), timedelta(seconds=2))
        self.assertEqual(message["run_id"], RUN)
        forbidden = cli.to_envelope({**payload, "collection_allowed": False}, now=now)
        self.assertIs(forbidden["collection_allowed"], False)

    def test_x09_rejects_invalid_age_and_retention_inputs(self):
        payload = self.fixture("X09")["payload"]
        for change in ({"token_age_h": -1}, {"token_age_h": True}, {"token_age_h": 10**10},
                       {"retention_h": 23}, {"retention_h": None}):
            with self.subTest(change=change), self.assertRaisesRegex(cli.CliError, next(iter(change))):
                cli.to_envelope({**payload, **change})


class BoundaryValueTests(unittest.TestCase):
    """`inject --value` sends the value next to a rule's limit (D-506)."""

    def setUp(self):
        self.scenario = cli.load_scenario()

    def message(self, ref, value):
        fixture, = cli.resolve_fixtures(ref, self.scenario)
        return cli.build_message(cli.with_value(fixture, value), RUN)[1]

    def test_value_replaces_the_reading_and_marks_the_event_id(self):
        for ref, value, event_id, field in (("X07", 500, "s07-rule-07-500", "shelf_weight"),
                                            ("X08", 9, "s07-rule-08-9", "customer_count"),
                                            ("X03", 800, "s07-event-03-800", "shelf_weight")):
            with self.subTest(ref=ref):
                payload = self.message(ref, value)
                self.assertEqual((payload["event_id"], payload["sensor_field"], payload["value"]),
                                 (event_id, field, value))

    def test_token_fixture_takes_the_age_in_hours(self):
        payload = self.message("X09", 23)
        age = datetime.now(timezone.utc) - datetime.fromisoformat(payload["timestamp"])
        self.assertLess(abs(age - timedelta(hours=23)), timedelta(seconds=2))
        self.assertEqual((payload["event_id"], payload["value"]), ("s07-rule-09-23", "synthetic-token-A"))

    def test_fixture_is_not_changed(self):
        fixture, = cli.resolve_fixtures("X07", self.scenario)
        before = dict(fixture["payload"])
        cli.with_value(fixture, 500)
        self.assertEqual(fixture["payload"], before)

    def test_fixtures_without_a_number_and_negative_values_are_refused(self):
        for ref, value in (("X02", 1), ("X05", 1), ("X21", 1), ("X22", 1), ("X24", 1), ("X07", -1)):
            fixture, = cli.resolve_fixtures(ref, self.scenario)
            with self.subTest(ref=ref), self.assertRaises(cli.CliError):
                cli.with_value(fixture, value)


class ResetTests(unittest.TestCase):
    def test_every_statement_is_scoped_to_the_run_by_parameter(self):
        statements = cli.reset_statements(RUN)
        self.assertIn("feature_tokens", cli.RESET_TABLES)
        self.assertEqual(len(statements), len(cli.RESET_TABLES))
        for (query, params), table in zip(statements, cli.RESET_TABLES):
            self.assertEqual(query, f"DELETE FROM {table} WHERE run_id = %s")
            self.assertEqual(params, (RUN,))

    def test_children_deleted_before_raw_events(self):
        tables = list(cli.RESET_TABLES)
        self.assertLess(tables.index("telemetry_events"), tables.index("raw_events"))

    def test_reset_refuses_unsafe_or_missing_run_id(self):
        for bad in ("", "%", "a' OR '1'='1", None):
            with self.assertRaises(cli.CliError, msg=repr(bad)):
                cli.reset_statements(bad)

    def test_reset_runs_all_statements_and_reports_counts(self):
        cursor = mock.MagicMock()
        cursor.rowcount = 3
        conn = mock.MagicMock()
        conn.__enter__.return_value = conn
        conn.cursor.return_value.__enter__.return_value = cursor
        result = cli.reset(RUN, lambda: conn)
        self.assertEqual(result, {t: 3 for t in cli.RESET_TABLES})
        executed = [c.args for c in cursor.execute.call_args_list]
        self.assertEqual(executed, cli.reset_statements(RUN))


class RunIdTests(unittest.TestCase):
    def test_env_run_id_wins(self):
        with mock.patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": RUN}):
            self.assertEqual(cli.live_run_id(), RUN)

    def test_missing_run_id_is_a_clean_error(self):
        env = {k: v for k, v in os.environ.items() if k != "PUBLIC_MQTT_RUN_ID"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(cli, "SECRETS_DIR", ROOT / "does-not-exist"):
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(cli.main(["run-id"]), 2)
            self.assertIn("no run ID", stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())


class SecretEnvTests(unittest.TestCase):
    def test_reads_exported_value_from_env_sh(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "env.sh").write_text(
                'export DATABASE_URL="postgresql://u:p@postgres:5432/db"\n'
                'export PUBLIC_MQTT_RUN_ID="${PUBLIC_MQTT_RUN_ID:-s07-x}"\n', encoding="utf-8")
            with mock.patch.object(cli, "SECRETS_DIR", Path(tmp)):
                self.assertEqual(cli.secret_env("DATABASE_URL"), "postgresql://u:p@postgres:5432/db")
                self.assertIsNone(cli.secret_env("MISSING"))

    def test_missing_env_sh_returns_none(self):
        with mock.patch.object(cli, "SECRETS_DIR", ROOT / "does-not-exist"):
            self.assertIsNone(cli.secret_env("DATABASE_URL"))


class ComposeSecretsTests(unittest.TestCase):
    """D-014b: no database password literal in the committed compose file."""

    def test_compose_has_no_database_password_literal(self):
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertNotIn("POSTGRES_PASSWORD:", text)
        self.assertNotRegex(text, r"postgresql://[^@\s]+:[^@\s]+@")
        self.assertIn("POSTGRES_PASSWORD_FILE: /run/s07-secrets/db_password", text)


if __name__ == "__main__":
    unittest.main()
