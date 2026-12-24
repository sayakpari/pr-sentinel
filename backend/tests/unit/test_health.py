from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app


def test_health_returns_ok() -> None:
    app = create_app()
    # Replace the real settings so the result does not depend on a local .env file.
    app.dependency_overrides[get_settings] = lambda: Settings(environment="test")

    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "test"}
