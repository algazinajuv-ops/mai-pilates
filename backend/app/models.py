from datetime import date

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Institute(Base):
    __tablename__ = "institutes"
    code: Mapped[str] = mapped_column(primary_key=True)


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str]
    name_key: Mapped[str] = mapped_column(index=True)


class Semester(Base):
    __tablename__ = "semesters"
    id: Mapped[int] = mapped_column(primary_key=True)
    academic_year: Mapped[int]
    season: Mapped[str]
    starts_on: Mapped[date | None]
    ends_on: Mapped[date | None]
    state: Mapped[str] = mapped_column(default="open")
    is_current: Mapped[bool] = mapped_column(default=False)
    review_state: Mapped[str] = mapped_column(default="pending")
    source_id: Mapped[int | None] = mapped_column(ForeignKey("semesters.id"))
    __table_args__ = (
        UniqueConstraint("academic_year", "season"),
        Index("one_current", "is_current", unique=True, sqlite_where=text("is_current = 1")),
        CheckConstraint("starts_on <= ends_on"),
        CheckConstraint("season IN ('autumn','spring')"),
        CheckConstraint("state IN ('open','finished','archived')"),
        CheckConstraint("review_state IN ('pending','deferred','done')"),
        CheckConstraint("source_id != id"),
    )


class Settings(Base):
    __tablename__ = "settings"
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id"), primary_key=True)
    first_year: Mapped[int] = mapped_column(default=20)
    senior: Mapped[int] = mapped_column(default=10)
    allow_double: Mapped[bool] = mapped_column(default=True)
    warning_months: Mapped[int] = mapped_column(default=1)
    __table_args__ = (
        CheckConstraint("first_year >= 0 AND senior >= 0 AND warning_months BETWEEN 0 AND 12"),
    )


class Enrollment(Base):
    __tablename__ = "enrollments"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id"))
    institute: Mapped[str | None] = mapped_column(ForeignKey("institutes.code"))
    group: Mapped[str]
    course: Mapped[int]
    status: Mapped[str] = mapped_column(default="active")
    notes: Mapped[str] = mapped_column(default="")
    archived: Mapped[bool] = mapped_column(default=False)
    needs_review: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (
        UniqueConstraint("semester_id", "student_id"),
        UniqueConstraint("id", "semester_id"),
        Index("ix_roster", "semester_id", "institute", "course", "group"),
        CheckConstraint("course BETWEEN 1 AND 9"),
        CheckConstraint("status IN ('active','inactive','graduated','unknown')"),
    )


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id"))
    date: Mapped[date]
    __table_args__ = (
        UniqueConstraint("id", "semester_id"),
        Index("ix_lesson_date", "semester_id", "date"),
    )


class Attendance(Base):
    __tablename__ = "attendance"
    lesson_id: Mapped[int] = mapped_column(primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(primary_key=True, index=True)
    semester_id: Mapped[int]
    points: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(["lesson_id", "semester_id"], ["lessons.id", "lessons.semester_id"]),
        ForeignKeyConstraint(
            ["enrollment_id", "semester_id"], ["enrollments.id", "enrollments.semester_id"]
        ),
        CheckConstraint("points IN (1,2)"),
    )


class SemesterResult(Base):
    __tablename__ = "semester_results"
    enrollment_id: Mapped[int] = mapped_column(ForeignKey("enrollments.id"), primary_key=True)
    result: Mapped[str]
    __table_args__ = (CheckConstraint("result IN ('passed','failed')"),)
