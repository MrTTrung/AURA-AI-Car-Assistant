"""Assistant API (Module 4.2d): ``POST /api/assistant/command``.

Understands one command with the local AI Brain and returns a reply. It never executes
an action, stores nothing and calls no vehicle, reminder or database service itself.
Authentication: the existing ``CurrentPrincipal`` (today only the development principal,
A-05; real authentication is still open, P-07).
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.core.auth import CurrentPrincipal
from app.core.correlation import get_correlation_id
from app.modules.assistant.schemas import (
    AssistantCommandRequest,
    AssistantCommandResponse,
    AssistantErrorResponse,
)
from app.modules.assistant.service import AssistantBrainError, AssistantService, ReplyKind

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])

# Only these brain errors get their own status; everything else is a generic 500.
_BRAIN_ERRORS: dict[str, tuple[int, str]] = {
    "local_llm_unavailable": (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "The local AI is not available. Please try again later.",
    ),
    "local_llm_timeout": (
        status.HTTP_504_GATEWAY_TIMEOUT,
        "The local AI did not answer in time. Please try again.",
    ),
}

_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"description": "Not authenticated"},
    422: {"description": "Invalid command (empty, too long, invalid characters)"},
    500: {"model": AssistantErrorResponse, "description": "Internal error (generic message)"},
    503: {"model": AssistantErrorResponse, "description": "Local AI not available"},
    504: {"model": AssistantErrorResponse, "description": "Local AI timed out"},
}


def get_assistant_service(request: Request) -> AssistantService:
    return request.app.state.assistant_service


Service = Annotated[AssistantService, Depends(get_assistant_service)]


def _error(status_code: int, detail: str, code: str | None = None) -> JSONResponse:
    body = AssistantErrorResponse(detail=detail, code=code, correlation_id=get_correlation_id())
    return JSONResponse(status_code=status_code, content=body.model_dump(exclude_none=True))


@router.post("/command", response_model=AssistantCommandResponse, responses=_RESPONSES)
def assistant_command(
    body: AssistantCommandRequest, principal: CurrentPrincipal, service: Service
) -> AssistantCommandResponse | JSONResponse:
    try:
        result = service.handle(body.command)
    except AssistantBrainError as exc:
        logger.warning("assistant brain error code=%s", exc.code)
        mapped = _BRAIN_ERRORS.get(exc.code)
        if mapped is None:
            return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")
        return _error(mapped[0], mapped[1], exc.code)
    except Exception as exc:
        # Handled here (not by the app-wide handler) so the response keeps the request's
        # correlation ID. Log the type only: the message could contain user text.
        logger.error("assistant unexpected error: %s", type(exc).__name__)
        return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")

    if result.kind is ReplyKind.INVALID_INPUT:
        # Passed the schema but the guard found nothing usable (e.g. only punctuation).
        return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, result.text, "invalid_command")
    return AssistantCommandResponse(
        kind=result.kind,
        reply=result.text,
        language=result.language,
        intent=result.intent,
        params=dict(result.params),
        missing=list(result.missing),
        control_category=result.control_category,
        executed=False,
    )
