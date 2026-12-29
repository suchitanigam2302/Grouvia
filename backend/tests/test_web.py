"""The production server: API and React app together."""

import pytest
from fastapi.testclient import TestClient

from app.web import create_site


@pytest.fixture
def site(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>React</title>")
    (tmp_path / "assets" / "app-123.js").write_text("run()")
    return TestClient(create_site(tmp_path))


def test_api_lives_under_api(site):
    assert site.get("/api/health").json() == {"status": "ok"}
    assert site.get("/api/groups").status_code == 401
    assert "auth/login" in site.get("/api/openapi.json").text


@pytest.mark.parametrize("path", ["/", "/login", "/trips/7/approval"])
def test_every_page_can_be_opened_directly(site, path):
    response = site.get(path)

    assert response.status_code == 200
    assert "React" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_missing_things_are_not_answered_with_a_page(site):
    assert site.get("/assets/app-123.js").text == "run()"
    assert site.get("/assets/old.js").status_code == 404
    assert site.get("/api/unknown").json() == {"detail": "Not Found"}
