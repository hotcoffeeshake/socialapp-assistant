from fastapi.testclient import TestClient

from social_assistant.api.server import create_app


def test_console_route_serves_ui_entry() -> None:
    client = TestClient(create_app())

    response = client.get("/console")

    assert response.status_code == 200
    assert "Control Console" in response.text


def test_settings_route_serves_ui_entry() -> None:
    client = TestClient(create_app())

    response = client.get("/admin/settings")

    assert response.status_code == 200
    assert "Control Console" in response.text
