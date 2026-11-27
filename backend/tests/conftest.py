import os
import sys
from pathlib import Path

# Tests never touch the real session database or call paid APIs.
os.environ.setdefault("COURTCUE_DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("COURTCUE_STT_PROVIDER", "none")
os.environ["ANTHROPIC_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Fresh database per test.
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from courtcue import db as dbmod
    from courtcue.live import runtime

    eng = create_engine(f"sqlite:///{tmp_path / 't.db'}", connect_args={"check_same_thread": False})
    local = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(dbmod, "engine", eng)
    monkeypatch.setattr(dbmod, "SessionLocal", local)
    monkeypatch.setattr(runtime, "SessionLocal", local)
    import courtcue.main as main

    monkeypatch.setattr(main, "SessionLocal", local)
    runtime._RUNTIMES.clear()
    from courtcue.main import app

    with TestClient(app) as c:
        yield c
    runtime._RUNTIMES.clear()
