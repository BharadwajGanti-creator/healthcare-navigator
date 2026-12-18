"""FastAPI application — stateless eligibility API."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.middleware import CorrelationIdMiddleware
from app.api.routes import eligibility, health
from app.contracts.common import ErrorCode, WorkflowError
from app.contracts.response import ApiErrorResponse
from app.settings import AppSettings, production_settings


def _check_readiness(settings: AppSettings) -> bool:
    from datetime import date

    from app.corpus.activation import load_active_pointer
    from app.rules.loader import RuleLoadError, load_active_rule_set

    if not settings.data_dir.exists():
        return False
    if load_active_pointer(settings.data_dir) is None:
        return False
    try:
        load_active_rule_set(
            settings.data_dir,
            assessment_date=date.today(),
            allow_test_only=settings.synthetic_artifacts_permitted,
            runtime_mode=settings.runtime_mode,
        )
    except RuleLoadError:
        return False
    return True


def create_app(settings: AppSettings | None = None) -> FastAPI:
    settings = settings or AppSettings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.readiness_ok = _check_readiness(settings)
        yield

    app = FastAPI(
        title="Healthcare Navigator API",
        version="0.1.0",
        description=(
            "Indicative GP Visit Card navigation. Examples use synthetic test data "
            "unless a live HSE-approved corpus and rule set are configured."
        ),
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            WorkflowError(
                code=ErrorCode.VALIDATION_ERROR,
                message="; ".join(
                    f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
                ),
            )
        ]
        body = ApiErrorResponse(errors=errors)
        return JSONResponse(status_code=422, content=body.model_dump(mode="json"))

    app.add_middleware(CorrelationIdMiddleware)
    app.include_router(health.router)
    app.include_router(eligibility.router)
    return app


# Import-safe default (production fail-closed). CLI / Uvicorn entry loads validated env settings.
app = create_app(production_settings())


def load_runtime_settings() -> AppSettings:
    """Validated settings from environment — used for Uvicorn and hcnav-api."""
    return AppSettings.from_env()


def run() -> None:
    import uvicorn

    settings = load_runtime_settings()
    uvicorn.run(create_app(settings), host="127.0.0.1", port=8000, reload=False)