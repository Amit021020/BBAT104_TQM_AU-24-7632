"""Pytest fixtures providing isolated temporary SQLite DBs & CSRF-aware role clients."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app
from app.config import TestConfig


class CsrfClient:
    """Thin wrapper over Flask test_client that transparently supplies session CSRF token."""

    def __init__(self, flask_client):
        self._c = flask_client
        self._token = self._fetch_csrf()

    def _fetch_csrf(self) -> str:
        res = self._c.get("/api/auth/csrf")
        return res.get_json()["csrf_token"]

    def login(self, username: str, password: str):
        res = self.post("/api/auth/login", json={"username": username, "password": password})
        if res.status_code == 200 and res.is_json:
            self._token = res.get_json().get("csrf_token", self._token)
        return res

    def logout(self):
        return self.post("/api/auth/logout")

    def get(self, *args, **kwargs):
        return self._c.get(*args, **kwargs)

    def _with_csrf(self, kwargs: dict, include_csrf: bool):
        headers = dict(kwargs.pop("headers", {}) or {})
        if include_csrf:
            headers.setdefault("X-CSRF-Token", self._token)
        kwargs["headers"] = headers
        return kwargs

    def post(self, *args, include_csrf: bool = True, **kwargs):
        return self._c.post(*args, **self._with_csrf(kwargs, include_csrf))

    def patch(self, *args, include_csrf: bool = True, **kwargs):
        return self._c.patch(*args, **self._with_csrf(kwargs, include_csrf))


@pytest.fixture()
def app(tmp_path: Path):
    db_file = tmp_path / "test_hms.db"
    backup_dir = tmp_path / "backups"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file
        BACKUP_DIR = backup_dir
        CHARTS_DIR = ROOT / "sqc" / "charts"

    application = create_app(LocalTestConfig, seed_demo=True)
    yield application


@pytest.fixture()
def client(app):
    return CsrfClient(app.test_client())


@pytest.fixture()
def make_client(app):
    def _factory(username: str | None = None, password: str | None = None) -> CsrfClient:
        c = CsrfClient(app.test_client())
        if username and password:
            res = c.login(username, password)
            assert res.status_code == 200, f"Login failed for {username}: {res.get_data(as_text=True)}"
        return c
    return _factory
