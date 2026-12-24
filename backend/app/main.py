"""Application entry point."""

from fastapi import FastAPI

from app.api import health


def create_app() -> FastAPI:
    """Build the app. A function lets each test have its own fresh copy."""
    app = FastAPI(title="PR Sentinel", version="0.1.0")
    app.include_router(health.router)
    return app


app = create_app()
