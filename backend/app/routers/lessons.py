from datetime import date as Date

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select

from app.common import DB, editable, require
from app.models import Attendance, Enrollment, Lesson, Semester, Settings, Student
from app.schemas import Input, Output

router = APIRouter(tags=["Занятия и посещаемость"])


class LessonCreate(Input):
    semester_id: int = Field(gt=0)
    date: Date


class LessonOut(Output):
    id: int
    semester_id: int
    date: Date


class Points(Input):
    points: int = Field(ge=1, le=2, strict=True)


class Change(Input):
    enrollment_id: int = Field(gt=0)
    points: int = Field(ge=0, le=2, strict=True)


class Batch(Input):
    marks: list[Change] = Field(min_length=1, max_length=2000)


class Mark(Output):
    lesson_id: int
    enrollment_id: int
    semester_id: int
    points: int


class Visit(Mark):
    date: Date


@router.post("/lessons", status_code=201, response_model=LessonOut)
def create_lesson(data: LessonCreate, db: DB):
    term = editable(db, data.semester_id)
    if (term.starts_on and data.date < term.starts_on) or (
        term.ends_on and data.date > term.ends_on
    ):
        raise HTTPException(422, "Дата занятия вне семестра")
    lesson = Lesson(**data.model_dump())
    db.add(lesson)
    db.flush()
    return lesson


@router.get("/lessons", response_model=list[LessonOut])
def lessons(semester_id: int, db: DB):
    require(db, Semester, semester_id)
    return db.scalars(
        select(Lesson).where(Lesson.semester_id == semester_id).order_by(Lesson.date, Lesson.id)
    ).all()


@router.get("/lessons/{lesson_id}/attendance", response_model=list[Mark])
def marks(lesson_id: int, db: DB):
    require(db, Lesson, lesson_id)
    return db.scalars(
        select(Attendance)
        .where(Attendance.lesson_id == lesson_id)
        .order_by(Attendance.enrollment_id)
    ).all()


def apply_marks(lesson_id: int, changes: list[Change], db: DB):
    lesson = require(db, Lesson, lesson_id)
    editable(db, lesson.semester_id)
    settings = require(db, Settings, lesson.semester_id)
    ids = {change.enrollment_id for change in changes}
    if len(ids) != len(changes):
        raise HTTPException(422, "В списке есть повторные отметки")
    roster = {
        r.id: r
        for r in db.scalars(
            select(Enrollment).where(
                Enrollment.id.in_(ids), Enrollment.semester_id == lesson.semester_id
            )
        )
    }
    if len(roster) != len(ids):
        raise HTTPException(409, "В списке есть запись вне семестра занятия")
    existing = {m.enrollment_id: m for m in marks(lesson_id, db)}
    for change in changes:
        record = roster[change.enrollment_id]
        old = existing.get(record.id)
        if change.points == 0:
            if old:
                db.delete(old)
            continue
        if old and old.points == change.points:
            continue
        if not old and (record.archived or record.status != "active"):
            raise HTTPException(409, "Новая отметка доступна только активным студенткам")
        if change.points == 2 and not settings.allow_double:
            raise HTTPException(409, "Двойное начисление отключено")
        if old:
            old.points = change.points
        else:
            db.add(
                Attendance(
                    semester_id=lesson.semester_id,
                    lesson_id=lesson.id,
                    enrollment_id=record.id,
                    points=change.points,
                )
            )
    db.flush()


@router.put("/lessons/{lesson_id}/attendance", response_model=list[Mark])
def update_marks(lesson_id: int, data: Batch, db: DB):
    apply_marks(lesson_id, data.marks, db)
    return marks(lesson_id, db)


@router.put("/lessons/{lesson_id}/attendance/{enrollment_id}", response_model=Mark)
def update_mark(lesson_id: int, enrollment_id: int, data: Points, db: DB):
    apply_marks(lesson_id, [Change(enrollment_id=enrollment_id, points=data.points)], db)
    return db.get(Attendance, (lesson_id, enrollment_id))


@router.delete("/lessons/{lesson_id}/attendance/{enrollment_id}", status_code=204)
def remove_mark(lesson_id: int, enrollment_id: int, db: DB):
    apply_marks(lesson_id, [Change(enrollment_id=enrollment_id, points=0)], db)


@router.get("/students/{student_id}/attendance")
def history(student_id: int, db: DB, semester_id: int | None = None) -> list[Visit]:
    require(db, Student, student_id)
    query = (
        select(Attendance, Lesson.date)
        .join(Lesson, Attendance.lesson_id == Lesson.id)
        .join(Enrollment, Enrollment.id == Attendance.enrollment_id)
        .where(Enrollment.student_id == student_id)
    )
    if semester_id is not None:
        require(db, Semester, semester_id)
        query = query.where(Attendance.semester_id == semester_id)
    return [
        Visit(**Mark.model_validate(mark).model_dump(), date=day)
        for mark, day in db.execute(query.order_by(Lesson.date, Lesson.id))
    ]
