"""JSON error responses (FR-003): 422 validation_error, 500 internal_error, 504 request_timeout.

Every response carries `request_id`, also in the `X-Request-ID` header. Spec 004: an unhandled
error is logged as one JSON `unhandled_error` event with the exception type only, never its
message or traceback (research R1, R2).
"""

from __future__ import annotations

import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from getnet_assistant.api.models import ErrorBody, ErrorDetail, ErrorResponse
from getnet_assistant.observability import emit_event

REQUEST_ID_HEADER = "X-Request-ID"
INTERNAL_MESSAGE = "An unexpected error occurred. Please try again."
TIMEOUT_MESSAGE = "The request took too long and no answer could be built. Please try again."
VALIDATION_MESSAGE = "The request body is invalid."


class InternalFailure(Exception):
    """A content-free stand-in for a failure whose message may hold request data."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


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


def error_type(exc: BaseException) -> str:
    """The exception class name only (an `InternalFailure` carries the original one)."""
    return exc.kind if isinstance(exc, InternalFailure) else type(exc).__name__


def log_unhandled(request_id: str, exc: BaseException) -> None:
    """Spec 004 (research R1, R2): one JSON `unhandled_error` event, type only. Never raises."""
    emit_event("unhandled_error", request_id=request_id, error_type=error_type(exc))


async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    """A last resort only: the HTTP middleware catches every exception from the routes."""
    request_id = request_id_of(request)
    log_unhandled(request_id, exc)
    return error_response(request_id, 500, "internal_error", INTERNAL_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_handler)
