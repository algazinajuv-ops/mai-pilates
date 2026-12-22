from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.common import DB, editable, require
from app.models import Enrollment, Institute, SemesterResult, Student
from app.schemas import (
    Card,
    EnrollmentCreate,
    EnrollmentPatch,
    Filters,
    NameInput,
    Record,
    ResultInput,
    StudentCreate,
)
from app.services.groups import GroupInfo, group_key, name_key, parse_group
from app.services.roster import records

router = APIRouter(tags=["Студентки"])


@router.get("/groups/parse")
def group_info(group: str = Query(min_length=1, max_length=80)) -> GroupInfo:
    info = parse_group(group)
    if not info:
        raise HTTPException(422, "Уточните институт и курс вручную")
    return info


@router.get("/institutes")
def institutes(db: DB) -> list[str]:
    return list(db.scalars(select(Institute.code).order_by(Institute.code)))


def place(db: DB, record: Enrollment, group: str, course: int | None, institute: str | None):
    info = parse_group(group)
    if not info and (course is None or not institute):
        raise HTTPException(422, "Укажите институт и курс вручную")
    code = institute or info.institute
    if not db.get(Institute, code):
        db.add(Institute(code=code))
        db.flush()
    record.group = group
    record.course = course or info.course
    record.institute = code


def save(db: DB, entry: Enrollment) -> Record:
    db.add(entry)
    db.flush()
    return records(db, enrollment_id=entry.id)[0]


def enroll(db: DB, student_id: int, data: StudentCreate | EnrollmentCreate) -> Record:
    entry = Enrollment(student_id=student_id, semester_id=data.semester_id)
    place(db, entry, data.group, data.course, data.institute)
    return save(db, entry)


@router.post("/students", status_code=201)
def create_student(data: StudentCreate, db: DB) -> Record:
    editable(db, data.semester_id)
    key = name_key(data.full_name)
    groups = db.scalars(
        select(Enrollment.group)
        .join(Student)
        .where(Enrollment.semester_id == data.semester_id, Student.name_key == key)
    )
    if any(group_key(g) == group_key(data.group) for g in groups):
        raise HTTPException(409, "Такая студентка уже записана в эту группу")
    student = Student(full_name=data.full_name, name_key=key)
    db.add(student)
    db.flush()
    return enroll(db, student.id, data)


@router.post("/enrollments", status_code=201)
def add_enrollment(data: EnrollmentCreate, db: DB) -> Record:
    editable(db, data.semester_id)
    require(db, Student, data.student_id)
    return enroll(db, data.student_id, data)


@router.get("/students")
def students(db: DB, filters: Annotated[Filters, Query()]) -> list[Record]:
    return records(db, filters)


@router.get("/students/{student_id}")
def card(student_id: int, db: DB) -> Card:
    student = require(db, Student, student_id)
    return Card(
        student_id=student.id,
        full_name=student.full_name,
        enrollments=records(db, student_id=student_id),
    )


@router.patch("/students/{student_id}")
def rename(student_id: int, data: NameInput, db: DB) -> Card:
    student = require(db, Student, student_id)
    student.full_name = data.full_name
    student.name_key = name_key(data.full_name)
    return card(student_id, db)


@router.patch("/enrollments/{enrollment_id}")
def edit_enrollment(enrollment_id: int, data: EnrollmentPatch, db: DB) -> Record:
    entry = require(db, Enrollment, enrollment_id)
    editable(db, entry.semester_id)
    if data.group is not None:
        place(db, entry, data.group, data.course, data.institute)
    elif data.course or data.institute:
        place(
            db, entry, entry.group, data.course or entry.course, data.institute or entry.institute
        )
    for field in data.model_fields_set - {"group", "course", "institute"}:
        setattr(entry, field, getattr(data, field))
    return save(db, entry)


@router.put("/enrollments/{enrollment_id}/result")
def set_result(enrollment_id: int, data: ResultInput, db: DB) -> Record:
    entry = require(db, Enrollment, enrollment_id)
    editable(db, entry.semester_id)
    existing = db.get(SemesterResult, enrollment_id)
    if data.result is not None:
        db.merge(SemesterResult(enrollment_id=enrollment_id, result=data.result))
    elif existing:
        db.delete(existing)
    return save(db, entry)
