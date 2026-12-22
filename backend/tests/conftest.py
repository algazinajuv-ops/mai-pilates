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
