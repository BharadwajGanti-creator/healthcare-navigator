from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict:
    return {"status": "live"}


@router.get("/health/ready")
def ready(request: Request) -> dict:
    settings = request.app.state.settings
    deps_ok = bool(getattr(request.app.state, "readiness_ok", False))
    if not deps_ok and not settings.allow_test_fixtures:
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="dependencies not ready")
    return {"status": "ready", "test_fixtures_allowed": settings.allow_test_fixtures}