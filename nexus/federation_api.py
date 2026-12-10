import os
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import Field

from .core.contracts import Record
from .federation import Federation
from .federation_contracts import AgentIdentity, AgentTask, ApprovalRequest, Id, Key, LeaseToken, Objective, TaskResult
from .federation_registry import AgentAccessDenied, AgentRateLimited


class FederationRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded(request):
            if request.method == "POST":
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 512 * 1024:
                        raise HTTPException(413, "Federation payload too large")
                    body.extend(chunk)

                async def receive():
                    return {"type": "http.request", "body": bytes(body)}

                request = Request(request.scope, receive)
            try:
                return await handler(request)
            except RequestValidationError as error:
                return JSONResponse({"detail": [{key: item[key] for key in ("loc", "msg", "type")}
                                               for item in error.errors()]}, status_code=422)

        return bounded


class AgentControl(Record):
    action: Literal["authorize", "revoke", "rotate"]


class ObjectiveControl(Record):
    action: Literal["pause", "resume", "cancel"]


class TaskControl(Record):
    action: Literal["cancel"]


class ProposalApproval(Record):
    attempt: int = Field(ge=1, le=5)
    index: int = Field(ge=0, le=2)


class ClaimRequest(Record):
    pass


class LeaseAction(Record):
    token: LeaseToken = Field(repr=False)


class Submission(LeaseAction):
    result: TaskResult


class Failure(LeaseAction):
    reason: Literal["temporarily_unavailable", "invalid_editorial_input", "provider_timeout", "provider_error"]
    retryable: bool = False


def _credential(request: Request):
    header = request.headers.get("Authorization", "")
    prefix, _, value = header.partition(" ")
    return value if prefix.casefold() == "bearer" and value else ""


def router(store):
    federation = Federation(store)
    routes = APIRouter(prefix="/api/federation", tags=["federation"], route_class=FederationRoute)
    operator = os.getenv("NEXUS_FEDERATION_OPERATOR_TOKEN", "")
    if operator and len(operator) < 32:
        raise ValueError("NEXUS_FEDERATION_OPERATOR_TOKEN requires at least 32 characters")

    def require_operator(request: Request):
        if not operator:
            raise HTTPException(503, "Federation operator credential is not configured")
        if not compare_digest(operator.encode(), _credential(request).encode()):
            raise HTTPException(403, "Operator credential required")

    @routes.get("")
    def status(request: Request):
        if _credential(request):
            require_operator(request)
            record = federation.overview() | {"operator_configured": True}
        else:
            if not request.client or request.client.host not in ("127.0.0.1", "::1"):
                raise HTTPException(403, "Local operator access required")
            record = federation.overview() | {"operator_configured": bool(operator)}
            record["agents"] = [{field: agent[field] for field in ("id", "name", "provider", "status")}
                                for agent in record["agents"]]
            record["objectives"] = [{field: item[field] for field in ("id", "state", "operation", "created")}
                                    for item in record["objectives"]]
            record["tasks"] = [{field: item[field] for field in ("id", "objective_id", "state", "attempts", "updated")}
                               for item in record["tasks"]]
            record["events"] = []
        return JSONResponse(record, headers={"Cache-Control": "no-store"})

    @routes.get("/tasks/{task_id}", dependencies=[Depends(require_operator)])
    def detail(task_id: Id):
        return JSONResponse(federation.task_detail(task_id), headers={"Cache-Control": "no-store"})

    @routes.post("/agents", status_code=201, dependencies=[Depends(require_operator)])
    def register(body: AgentIdentity):
        return JSONResponse(federation.register(body), status_code=201, headers={"Cache-Control": "no-store"})

    @routes.post("/agents/{agent_id}/control", dependencies=[Depends(require_operator)])
    def control_agent(agent_id: Key, body: AgentControl):
        return JSONResponse(federation.agent_control(agent_id, body.action), headers={"Cache-Control": "no-store"})

    @routes.post("/objectives", status_code=201, dependencies=[Depends(require_operator)])
    def objective(body: Objective):
        return {"id": federation.objective(body)}

    @routes.post("/objectives/{objective_id}/control", dependencies=[Depends(require_operator)])
    def control_objective(objective_id: Id, body: ObjectiveControl):
        federation.objective_control(objective_id, body.action)
        return {"id": objective_id}

    @routes.post("/tasks", status_code=202, dependencies=[Depends(require_operator)])
    def task(body: AgentTask):
        return {"id": federation.task(body)}

    @routes.post("/tasks/{task_id}/control", dependencies=[Depends(require_operator)])
    def control_task(task_id: Id, _: TaskControl):
        federation.cancel(task_id)
        return {"id": task_id}

    @routes.post("/tasks/{task_id}/review", dependencies=[Depends(require_operator)])
    def review(task_id: Id, body: ApprovalRequest):
        federation.review(task_id, body)
        return {"id": task_id}

    @routes.post("/tasks/{task_id}/proposals", status_code=202, dependencies=[Depends(require_operator)])
    def proposal(task_id: Id, body: ProposalApproval):
        return {"id": federation.approve_proposal(task_id, body.attempt, body.index)}

    def worker_request(request, action, *args):
        try:
            return action(_credential(request), *args)
        except AgentAccessDenied:
            raise HTTPException(401, "Worker credential required", headers={"WWW-Authenticate": "Bearer"}) from None
        except AgentRateLimited:
            raise HTTPException(429, "Worker request rate exceeded", headers={"Retry-After": "60"}) from None

    @routes.post("/worker/heartbeat")
    def heartbeat(request: Request, _: ClaimRequest):
        return worker_request(request, federation.heartbeat)

    @routes.post("/worker/claim", response_model=None)
    def claim(request: Request, _: ClaimRequest):
        handoff = worker_request(request, federation.claim)
        if handoff is None:
            return Response(status_code=204)
        return JSONResponse(handoff.model_dump(mode="json"), headers={"Cache-Control": "no-store"})

    @routes.post("/worker/tasks/{task_id}/start")
    def start(request: Request, task_id: Id, body: LeaseAction):
        worker_request(request, federation.start, task_id, body.token)
        return {"id": task_id}

    @routes.post("/worker/tasks/{task_id}/result")
    def result(request: Request, task_id: Id, body: Submission):
        worker_request(request, federation.submit, task_id, body.token, body.result)
        return {"id": task_id}

    @routes.post("/worker/tasks/{task_id}/fail")
    def fail(request: Request, task_id: Id, body: Failure):
        worker_request(request, federation.fail, task_id, body.token, body.reason, body.retryable)
        return {"id": task_id}

    return routes
