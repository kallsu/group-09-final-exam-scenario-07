import json
from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from app.entities.actuator import ActuatorError, COMMANDS


class ActuatorRoutes:
    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1")
        self.router.add_api_route("/actuators", self.actuators, methods=["GET"])
        self.router.add_api_route("/actuators/{device_id}/commands", self.command, methods=["POST"], status_code=202,
            responses={code: {"description": text} for code, text in {
                400: "Invalid command", 401: "Bearer identity required", 403: "Operator scope required",
                404: "Unknown device", 409: "Command conflict", 503: "Command service unavailable"}.items()},
            openapi_extra={"security": [{"OperatorBearer": []}], "requestBody": {"required": True,
                "content": {"application/json": {"schema": {"type": "object", "required": ["command"],
                    "additionalProperties": False, "properties": {
                        "command": {"type": "string", "enum": list(COMMANDS)},
                        "event_id": {"type": "string", "pattern": "^[A-Za-z0-9-]{1,64}$"}}}}}}})

    def actuators(self):
        return self.service.actuators()

    async def command(self, device_id: str, request: Request):
        # Authorize before parsing the body or invoking any command operation.
        await run_in_threadpool(request.app.state.identity.require,
                                request.headers.getlist("authorization"), "operator")
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 8192:
                raise ActuatorError(400, "invalid_request", "Command body is too large.")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            raise ActuatorError(400, "invalid_request", "Expected a JSON command object.") from None
        return await run_in_threadpool(self.service.command, device_id, payload)
