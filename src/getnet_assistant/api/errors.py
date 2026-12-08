"""JSON error responses (FR-003): 422 validation_error, 500 internal_error, 504 request_timeout.

Every response carries `request_id`, also in the `X-Request-ID` header. Logged text goes through
the shared masking (spec 002 FR-012, FR-015) and never includes exception messages.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from getnet_assistant.api.models import ErrorBody, ErrorDetail, ErrorResponse
from getnet_assistant.guardrails.pii import mask_text

logger = logging.getLogger("getnet_assistant.api")

REQUEST_ID_HEADER = "X-Request-ID"
INTERNAL_MESSAGE = "An unexpected error occurred. Please try again."
TIMEOUT_MESSAGE = "The request took too long and no answer could be built. Please try again."
VALIDATION_MESSAGE = "The request body is invalid."


class InternalFailure(Exception):
    """A content-free stand-in for a failure whose message may hold request data."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def log_error(message: str) -> None:
    logger.error("%s", mask_text(message)[0])


def request_id_of(request: Request) -> str:
    request_id = getattr(request.state, "request_id", None)
    if not request_id:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
    return request_id


def error_response(
    request_id: str,
    status: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details or []),  # type: ignore[arg-type]
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(mode="json"),
        headers={REQUEST_ID_HEADER: request_id},
    )


def _field(loc: tuple) -> str:
    parts = [str(p) for p in loc if p != "body"]
    return ".".join(parts) if parts else "body"


async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for error in exc.errors():
        loc = tuple(error.get("loc", ()))
        message = error.get("msg", "invalid value")
        if error.get("type") == "json_invalid":
            message = "Malformed JSON body."
            loc = ("body",)
        elif error.get("type") == "extra_forbidden":
            message = "Unknown field."
        details.append(ErrorDetail(field=_field(loc), message=message))
    return error_response(
        request_id_of(request), 422, "validation_error", VALIDATION_MESSAGE, details
    )


async def http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if exc.status_code == 422:
        return error_response(request_id_of(request), 422, "validation_error", VALIDATION_MESSAGE)
    if exc.status_code >= 500:
        return error_response(request_id_of(request), 500, "internal_error", INTERNAL_MESSAGE)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": request_id_of(request)},
        headers={REQUEST_ID_HEADER: request_id_of(request)},
    )


async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = request_id_of(request)
    kind = exc.kind if isinstance(exc, InternalFailure) else type(exc).__name__
    log_error(f"unhandled error request_id={request_id} type={kind}")
    return error_response(request_id, 500, "internal_error", INTERNAL_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_handler)
