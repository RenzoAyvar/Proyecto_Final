from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import create_engine
from starlette.middleware.base import RequestResponseEndpoint

from .errors import install_error_handlers
from .routes import router
from .settings import Settings


logger = logging.getLogger("identity.request")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = Settings.from_environment()
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    app.state.settings = settings
    app.state.engine = engine
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="EduTrack Identity", lifespan=lifespan)
install_error_handlers(app)
app.include_router(router)


@app.middleware("http")
async def request_context(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    request_id = str(uuid4())
    request.state.request_id = request_id
    try:
        response = await call_next(request)
    except Exception as error:
        logger.error(
            "Request failed request_id=%s exception_type=%s",
            request_id,
            type(error).__name__,
        )
        response = JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An internal error occurred",
                    "request_id": request_id,
                }
            },
        )
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "identity"}
