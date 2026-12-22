from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Semester

DB = Annotated[Session, Depends(get_session, scope="function")]


def require[T](db: Session, model: type[T], key: int) -> T:
    item = db.get(model, key)
    if item is None:
        raise HTTPException(404, "Запись не найдена")
    return item


def editable(db: Session, semester_id: int) -> Semester:
    term = require(db, Semester, semester_id)
    if term.state != "open":
        raise HTTPException(409, "Семестр закрыт для изменений")
    return term
