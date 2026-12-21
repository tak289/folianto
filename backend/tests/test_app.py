from pathlib import Path

from fastapi.testclient import TestClient
from procrastinate import testing

from folianto import jobs
from folianto.app import SWAGGER_UI_CDN, create_app, swagger_ui_assets
from folianto.config import Settings


def test_health() -> None:
    response = TestClient(create_app(Settings())).get("/api/v1/health")
    assert response.json() == {"status": "ok"}


def test_openapi_metadata() -> None:
    schema = TestClient(create_app(Settings())).get("/api/openapi.json").json()
    assert schema["openapi"].startswith("3.1")
    assert schema["info"]["license"]["identifier"] == "AGPL-3.0-or-later"
    assert all(path.startswith(("/api/v1/", "/.well-known/")) for path in schema["paths"])
    assert {"/api/v1/search", "/api/v1/documents/{document_id}/file"} <= set(schema["paths"])


def test_api_docs_page() -> None:
    response = TestClient(create_app(Settings())).get("/api/docs")
    assert response.status_code == 200
    assert "/api/openapi.json" in response.text


def test_swagger_ui_assets_from_cdn_without_frontend() -> None:
    assert swagger_ui_assets(None)["swagger_js_url"].startswith(SWAGGER_UI_CDN)


def test_swagger_ui_assets_bundled_with_frontend(tmp_path: Path) -> None:
    (tmp_path / "swagger-ui").mkdir()
    (tmp_path / "swagger-ui" / "swagger-ui-bundle.js").write_text("")
    assert swagger_ui_assets(tmp_path) == {
        "swagger_js_url": "/swagger-ui/swagger-ui-bundle.js",
        "swagger_css_url": "/swagger-ui/swagger-ui.css",
        "swagger_favicon_url": "/swagger-ui/favicon-32x32.png",
    }


def test_serves_frontend_when_static_dir_exists(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<h1>Folianto</h1>")
    client = TestClient(create_app(Settings(static_dir=tmp_path)))
    assert "Folianto" in client.get("/").text


def test_no_frontend_without_static_dir() -> None:
    assert TestClient(create_app(Settings())).get("/").status_code == 404


def test_job_queue_is_open_while_the_server_runs() -> None:
    connector = testing.InMemoryConnector()
    with jobs.app.replace_connector(connector), TestClient(create_app(Settings())):
        assert connector.states == ["open_async"]
    assert connector.states == ["open_async", "closed_async"]
