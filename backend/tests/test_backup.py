import sqlite3
from contextlib import closing

import pytest

from app.backup import backup, restore, verify
from app.lock import exclusive


def test_restore(db_path):
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("INSERT INTO students(full_name,name_key) VALUES('Тест','тест')")
        db.commit()
        copy = backup(db_path)
        db.execute("UPDATE students SET full_name='Пример'")
        db.commit()
    verify(copy)
    with exclusive(db_path), pytest.raises(RuntimeError, match="занят"):
        restore(db_path, copy)
    previous = restore(db_path, copy)
    with closing(sqlite3.connect(previous)) as db:
        assert db.execute("SELECT full_name FROM students").fetchone() == ("Пример",)
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute("SELECT full_name FROM students").fetchone() == ("Тест",)
    verify(db_path)


def test_refuse_invalid_or_incompatible(db_path, tmp_path):
    original = db_path.read_bytes()
    bad = tmp_path / "broken.db"
    bad.write_bytes(b"not a database")
    with pytest.raises(sqlite3.Error):
        restore(db_path, bad)
    copy = backup(db_path)
    with closing(sqlite3.connect(copy)) as db:
        db.execute("DROP TABLE attendance")
        db.commit()
    with pytest.raises(ValueError):
        restore(db_path, copy)
    assert db_path.read_bytes() == original
    assert not list(tmp_path.glob("backups/before-*"))


def test_blocks_live_replace(client, db_path):
    copy = backup(db_path)
    with pytest.raises(RuntimeError):
        restore(db_path, copy)
    assert client.get("/health").status_code == 200


def test_recover_missing_file(db_path, tmp_path):
    copy = backup(db_path)
    target = tmp_path / "new.sqlite3"
    assert restore(target, copy) is None
    verify(target)
