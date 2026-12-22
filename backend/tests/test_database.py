import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import transaction
from app.migrations import migrate
from app.models import Attendance, Enrollment, Lesson, Semester, Student


def test_database_constraints_and_rollback(engine, db_path):
    with transaction(engine) as db:
        db.add_all([Semester(academic_year=2026, season=s) for s in ["autumn", "spring"]])
        db.add(Student(full_name="Пример", name_key="пример"))
        db.flush()
        db.add(Enrollment(semester_id=1, student_id=1, group="М10-101БВ", course=1))
        from datetime import date

        db.add_all([Lesson(semester_id=i, date=date(2027, 2, 1)) for i in [1, 2]])
    for lesson_id, points in [(2, 1), (1, 3)]:
        with pytest.raises(IntegrityError), transaction(engine) as db:
            db.add(Student(full_name="Тест", name_key="тест"))
            db.add(Attendance(semester_id=1, lesson_id=lesson_id, enrollment_id=1, points=points))
    with transaction(engine) as db:
        db.add(Attendance(semester_id=1, lesson_id=1, enrollment_id=1, points=1))
    with pytest.raises(IntegrityError), transaction(engine) as db:
        db.add(Attendance(semester_id=1, lesson_id=1, enrollment_id=1, points=2))
    migrate(db_path)
    with transaction(engine) as db:
        assert len(db.scalars(select(Student)).all()) == 1
        assert db.get(Attendance, (1, 1)).points == 1
