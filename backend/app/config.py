import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    default = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local" / "share")) / "MAIPilates"
    return Path(os.getenv("MAI_DATA_DIR", default)).resolve() / "journal.sqlite3"
