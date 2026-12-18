from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def _error_body(request: Request, code: str, message: str) -> dict[str, object]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": getattr(request.state, "request_id", "unknown"),
        }
    }


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request,
        error: StarletteHTTPException,
    ) -> JSONResponse:
        detail = error.detail
        if isinstance(detail, dict):
            code = detail.get("code")
            message = detail.get("message")
        else:
            code = None
            message = None

        if not isinstance(code, str) or not isinstance(message, str):
            status_errors = {
                404: ("not_found", "Resource not found"),
                405: ("method_not_allowed", "Method not allowed"),
            }
            code, message = status_errors.get(
                error.status_code,
                ("request_failed", "The request could not be completed"),
            )
        return JSONResponse(
            status_code=error.status_code,
            content=_error_body(request, code, message),
            headers=error.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        _: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_body(
                request,
                "validation_error",
                "Request validation failed",
            ),
        )
