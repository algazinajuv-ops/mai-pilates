from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from alembic import command
from app.config import ROOT


def migrate(path: Path) -> None:
    config = Config(ROOT / "alembic.ini")
    config.attributes["path"] = path
    command.upgrade(config, "head")


def head() -> str:
    return ScriptDirectory.from_config(Config(ROOT / "alembic.ini")).get_current_head()
