from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.common import require
from app.models import (
    Attendance,
    Enrollment,
    Institute,
    Semester,
    SemesterResult,
    Settings,
    Student,
)
from app.schemas import Filters, Record
from app.services.groups import group_key, name_key, parse_group


def records(
    db: Session,
    filters: Filters | None = None,
    *,
    student_id: int | None = None,
    enrollment_id: int | None = None,
) -> list[Record]:
    visits = select(
        Attendance.enrollment_id,
        func.count().label("actual"),
        func.sum(Attendance.points).label("earned"),
    ).group_by(Attendance.enrollment_id)
    if filters:
        require(db, Semester, filters.semester_id)
        visits = visits.where(Attendance.semester_id == filters.semester_id)
    visits = visits.subquery()
    query = (
        select(
            Enrollment,
            Student.full_name,
            Settings,
            SemesterResult.result,
            visits.c.actual,
            visits.c.earned,
        )
        .select_from(Enrollment)
        .join(Student, Student.id == Enrollment.student_id)
        .join(Settings, Settings.semester_id == Enrollment.semester_id)
        .outerjoin(SemesterResult, SemesterResult.enrollment_id == Enrollment.id)
        .outerjoin(visits, visits.c.enrollment_id == Enrollment.id)
        .order_by(Student.name_key, Enrollment.id)
    )
    if student_id is not None:
        query = query.where(Enrollment.student_id == student_id)
    if enrollment_id is not None:
        query = query.where(Enrollment.id == enrollment_id)
    if filters:
        for field in ("semester_id", "institute", "course", "status", "archived", "needs_review"):
            value = getattr(filters, field)
            if value is not None:
                query = query.where(getattr(Enrollment, field) == value)
        if filters.q:
            query = query.where(Student.name_key.contains(name_key(filters.q), autoescape=True))
        if filters.result:
            result = None if filters.result == "unset" else filters.result
            query = query.where(SemesterResult.result == result)
    rows = []
    for enrollment, name, settings, result, actual, earned in db.execute(query):
        if filters and filters.group and group_key(enrollment.group) != group_key(filters.group):
            continue
        required = settings.first_year if enrollment.course == 1 else settings.senior
        missing = max(0, required - (earned or 0))
        if filters and filters.met is not None and filters.met != (missing == 0):
            continue
        rows.append(
            Record(
                enrollment_id=enrollment.id,
                student_id=enrollment.student_id,
                semester_id=enrollment.semester_id,
                full_name=name,
                group=enrollment.group,
                course=enrollment.course,
                institute=enrollment.institute,
                archived=enrollment.archived,
                status=enrollment.status,
                notes=enrollment.notes,
                needs_review=enrollment.needs_review,
                actual_visits=actual or 0,
                earned_visits=earned or 0,
                required_visits=required,
                missing=missing,
                met=missing == 0,
                result=result,
            )
        )
    return rows


def place(db: Session, record: Enrollment, group: str, course: int | None, institute: str | None):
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
