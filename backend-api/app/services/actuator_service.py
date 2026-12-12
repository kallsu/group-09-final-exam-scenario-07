"""S07 broker acknowledgement and independent device confirmation are separate."""
from collections import OrderedDict
from datetime import datetime, timezone
from threading import RLock
import time
from uuid import uuid4
from app.entities.actuator import ActuatorError, COMMANDS, command_request, public_status, safe_id
from app.entities.actuator_transport_port import ActuatorTransportPort


class ActuatorService:
    REPORT_HISTORY_LIMIT = 256
    COMMAND_HISTORY_LIMIT = 256

    def __init__(self, transport: ActuatorTransportPort, clock=time.monotonic,
                 utcnow=lambda: datetime.now(timezone.utc), run_id=None):
        self.transport = transport
        self.run_id = run_id if run_id is not None else getattr(transport, "run_id", None)
        self.clock, self.utcnow = clock, utcnow
        self._lock = RLock()
        self._commands, self._reports = OrderedDict(), OrderedDict()
        self._latest, self._observed = {}, {}
        self._generation = 0

    def start(self):
        self.transport.start(self.receive, self.reconnected)

    def stop(self):
        self.transport.stop()

    def reconnected(self):
        with self._lock:
            self._generation += 1

    def _expire(self):
        for command in self._commands.values():
            if command["state"] == "pending" and self.clock() - command["monotonic"] >= 10:
                command["state"] = "timed_out"

    @staticmethod
    def _response(command):
        return {"command_event_id": command["command_event_id"], "state": command["state"]}

    def command(self, device_id, payload):
        name, event_id = command_request(device_id, payload)
        if not safe_id(self.run_id):
            raise ActuatorError(503, "service_unavailable", "Command transport is unavailable.")
        event_id = event_id or str(uuid4())
        actuator = COMMANDS[name][0]
        with self._lock:
            self._expire()
            existing = self._commands.get(event_id)
            if existing:
                if existing["command"] != name:
                    raise ActuatorError(409, "event_id_conflict", "event_id already identifies a different command.")
                if existing["state"] in ("pending", "observed"):
                    if existing["state"] == "pending" and not existing["acknowledged"]:
                        raise ActuatorError(409, "publication_pending", "MQTT publication is still pending.")
                    return self._response(existing)
                raise ActuatorError(409, "command_not_replayed", "Use a fresh event_id after a failed or timed-out command.")
            previous = self._commands.get(self._latest.get(actuator))
            if previous and previous["state"] == "pending":
                raise ActuatorError(409, "command_pending", "A command is already pending for this actuator.")
            command = dict(command_event_id=event_id, command=name, state="pending",
                           requested_at=self.utcnow(), monotonic=self.clock(), acknowledged=False)
            self._commands[event_id] = command
            self._latest[actuator] = event_id
            if len(self._commands) > self.COMMAND_HISTORY_LIMIT:
                oldest = next(key for key, item in self._commands.items() if item["state"] != "pending")
                del self._commands[oldest]
        event = dict(event_id=event_id, run_id=self.run_id, device_id="SHOP-01",
                     timestamp=command["requested_at"].isoformat().replace("+00:00", "Z"),
                     command=name, role="operator")
        try:
            published = self.transport.publish(event, timeout=2)
        except Exception:
            published = False
        with self._lock:
            command["acknowledged"] = bool(published)
            if not published and command["state"] != "observed":
                command["state"] = "publication_failed"
                raise ActuatorError(503, "publication_failed", "MQTT publication was not acknowledged.")
            return self._response(command)

    def receive(self, payload):
        try:
            report = public_status(payload, self.run_id)
        except (ValueError, TypeError):
            return False
        if not self.transport.connected:
            return False
        with self._lock:
            self._expire()
            if report["event_id"] in self._reports:
                return False
            self._reports[report["event_id"]] = None
            if len(self._reports) > self.REPORT_HISTORY_LIMIT:
                self._reports.popitem(last=False)
            self._observed[report["actuator"]] = dict(
                report=report, received_at=self.utcnow(), monotonic=self.clock(), generation=self._generation)
            command = self._commands.get(report["command_event_id"])
            if (command and command["state"] == "pending"
                    and (report["actuator"], report["reported_state"]) == COMMANDS[command["command"]]):
                command["state"] = "observed"
            return True

    def actuators(self):
        with self._lock:
            self._expire()
            states = []
            for actuator, _ in COMMANDS.values():
                observed = self._observed.get(actuator)
                projection = dict(state="unknown", report=None, received_at=None)
                if observed:
                    fresh = (self.transport.connected and observed["generation"] == self._generation
                             and self.clock() - observed["monotonic"] < 15)
                    projection = dict(state="fresh" if fresh else "stale",
                                      report=dict(observed["report"]), received_at=observed["received_at"])
                command = self._commands.get(self._latest.get(actuator))
                states.append(dict(device_id="SHOP-01", actuator=actuator, observed=projection,
                    command={k: v for k, v in command.items() if k not in ("monotonic", "acknowledged")} if command else None))
            return {"actuators": states}
