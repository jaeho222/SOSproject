import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://sos:sos@localhost:5432/sos_test")
for key in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "EXAONE_BASE_URL"):
    os.environ.pop(key, None)  # 테스트가 실제 모델을 부르지 않게 한다

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import BACKEND, Settings, get_settings
from app.db import SessionLocal, engine
from app.main import app
from s4_retrieve import store
from s4_retrieve.embed import NgramEmbedder
from s4_retrieve.load import load_context


@pytest.fixture(scope="session")
def database():
    # 테스트가 실수로 개발 DB를 비우지 않게 막는다.
    assert engine.url.database.endswith("_test"), "테스트 DB 이름은 _test로 끝나야 합니다"
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config(str(BACKEND / "alembic.ini"), attributes={}), "head")
    with SessionLocal() as s:
        load_context(s)
        store.embed_missing(s, NgramEmbedder())


@pytest.fixture
def session(database):
    with SessionLocal() as s:
        yield s
    with engine.begin() as c:
        # 이력은 지울 수 없게 막혀 있어서 테스트만 잠깐 트리거를 끈다
        c.execute(text("ALTER TABLE approval_events DISABLE TRIGGER USER"))
        c.execute(text("TRUNCATE reviews, jobs, llm_calls, workers RESTART IDENTITY CASCADE"))
        c.execute(text("ALTER TABLE approval_events ENABLE TRIGGER USER"))


@pytest.fixture
def settings(tmp_path):
    return Settings(storage_dir=tmp_path, embedder="ngram", retry_seconds=0, daily_budget_usd=5)


@pytest.fixture
def client(session, settings):
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()
