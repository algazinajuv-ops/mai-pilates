import pytest

from app.database import make_engine
from app.migrations import migrate


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setenv("MAI_DATA_DIR", str(tmp_path))
    path = tmp_path / "journal.sqlite3"
    migrate(path)
    return path


@pytest.fixture
def engine(db_path):
    engine = make_engine(db_path)
    yield engine
    engine.dispose()


@pytest.fixture
def client(db_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(db_path), base_url="http://127.0.0.1:8000") as client:
        yield client


@pytest.fixture
def term(engine):
    from app.database import transaction
    from app.models import Semester, Settings

    with transaction(engine) as db:
        item = Semester(academic_year=2026, season="spring")
        db.add(item)
        db.flush()
        db.add(Settings(semester_id=item.id))
        return item.id
