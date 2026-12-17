import pytest
import fakeredis
from sqlalchemy import create_engine
from fastapi.testclient import TestClient
from app import routes, state
from app.workers import jobs


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "ROOT", tmp_path)
    monkeypatch.setattr(state, "db", create_engine("sqlite:///" + str(tmp_path / "test.db")))
    monkeypatch.setattr(state, "cache", fakeredis.FakeRedis())
    monkeypatch.setattr(routes, "enqueue", jobs.run)
    with TestClient(routes.app, headers={"X-DocKit": "1"}) as api:
        yield api
    state.db.dispose()
