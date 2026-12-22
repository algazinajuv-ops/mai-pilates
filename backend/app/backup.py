"""Offline maintenance. Restore is deliberately not exposed over HTTP."""

import argparse
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config import database_path
from app.lock import exclusive
from app.migrations import head
from app.models import Base


def readonly(path: Path):
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Файл базы отсутствует или пуст")
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def verify(path: Path) -> None:
    with readonly(path) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Повреждён файл SQLite")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Нарушены связи в журнале")
        if db.execute("SELECT version_num FROM alembic_version").fetchall() != [(head(),)]:
            raise ValueError("Несовместимая версия базы")
        for table in Base.metadata.sorted_tables:
            found = {row[1] for row in db.execute(f'PRAGMA table_info("{table.name}")')}
            if found != set(table.columns.keys()):
                raise ValueError("Неполная структура журнала")
        if db.execute(
            "SELECT id FROM semesters EXCEPT SELECT semester_id FROM settings"
        ).fetchone():
            raise ValueError("Отсутствуют настройки семестра")


def destination(path: Path, label: str) -> Path:
    directory = path.parent / "backups"
    directory.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return directory / f"{label}-{stamp}-{uuid4().hex[:8]}.sqlite3"


def snapshot(source: Path, target: Path) -> None:
    with readonly(source) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    verify(target)


def backup(path: Path) -> Path:
    target = destination(path, "journal")
    temporary = target.with_suffix(".partial")
    try:
        snapshot(path, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def restore(path: Path, source: Path) -> Path | None:
    if source.resolve() == path.resolve():
        raise ValueError("Укажите отдельную резервную копию")
    with exclusive(path):
        if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
            raise RuntimeError(
                "Обнаружен незакрытый журнал SQLite. Проверьте базу перед восстановлением"
            )
        verify(source)
        staged = path.with_name(f".{uuid4().hex}.sqlite3")
        previous = None
        try:
            snapshot(source, staged)
            if path.exists():
                previous = destination(path, "before-restore")
                # Preserve even a damaged original as-is for manual recovery.
                shutil.copyfile(path, previous)
                with previous.open("r+b") as stream:
                    os.fsync(stream.fileno())
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)
        return previous


def main():
    parser = argparse.ArgumentParser(description="Резервные копии журнала")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("create")
    commands.add_parser("verify").add_argument("file", type=Path)
    recovery = commands.add_parser("restore")
    recovery.add_argument("file", type=Path)
    recovery.add_argument("--confirm", action="store_true", required=True)
    args = parser.parse_args()
    path = database_path()
    try:
        if args.action == "create":
            print(backup(path))
        elif args.action == "verify":
            verify(args.file)
            print("Копия проверена")
        else:
            previous = restore(path, args.file)
            print("База восстановлена")
            if previous:
                print("Исходный файл сохранён", previous)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(f"Операция не выполнена. {exc}")


if __name__ == "__main__":
    main()
