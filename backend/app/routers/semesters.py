from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import func, select, update

from app.common import DB, editable, require
from app.models import Enrollment, Lesson, Semester, Settings
from app.schemas import Course, Group, Identifier, Input, InstituteCode, Output, Patch
from app.services.groups import promote
from app.services.roster import place

router = APIRouter(prefix="/semesters", tags=["Семестры"])
Season = Literal["autumn", "spring"]
ReviewState = Literal["pending", "deferred", "done"]
QUESTIONS = [
    "Есть ли новые студентки?",
    "Кто перестал посещать секцию?",
    "У кого изменилась группа?",
    "Кого перевести в архив?",
    "Актуальны ли нормы посещаемости?",
]


class SemesterCreate(Input):
    academic_year: int = Field(ge=1900, le=9998)
    season: Season
    starts_on: date | None = None
    ends_on: date | None = None


class SemesterPatch(Patch):
    academic_year: int | None = Field(default=None, ge=1900, le=9998)
    season: Season | None = None
    starts_on: date | None = None
    ends_on: date | None = None


class SemesterOut(Output):
    id: int
    academic_year: int
    season: Season
    starts_on: date | None
    ends_on: date | None
    state: Literal["open", "finished", "archived"]
    review_state: ReviewState
    is_current: bool
    source_id: Identifier | None


class Options(Patch):
    first_year: int | None = Field(default=None, ge=0, le=1000)
    senior: int | None = Field(default=None, ge=0, le=1000)
    allow_double: bool | None = None
    warning_months: int | None = Field(default=None, ge=0, le=12)


class SettingsOut(Output):
    semester_id: Identifier
    first_year: int
    senior: int
    allow_double: bool
    warning_months: int


class Review(Input):
    state: ReviewState


class Questions(Output):
    state: ReviewState
    questions: list[str]


class Override(Input):
    student_id: Identifier
    group: Group
    course: Course
    institute: InstituteCode


class Transfer(Input):
    source_id: Identifier
    confirm_promotion: bool = Field(False, strict=True)
    overrides: list[Override] = Field(default_factory=list)


class Transferred(Output):
    transferred: int
    already_enrolled: int
    needs_review: int


def validate_dates(term: Semester):
    if any(day and day.year < 1900 for day in (term.starts_on, term.ends_on)):
        raise HTTPException(422, "Проверьте год начала и окончания семестра")
    if term.starts_on and term.ends_on and term.starts_on > term.ends_on:
        raise HTTPException(422, "Семестр заканчивается раньше начала")


@router.post("", status_code=201, response_model=SemesterOut)
def create(data: SemesterCreate, db: DB):
    term = Semester(**data.model_dump())
    validate_dates(term)
    db.add(term)
    db.flush()
    db.add(Settings(semester_id=term.id))
    return term


@router.get("", response_model=list[SemesterOut])
def semesters(db: DB):
    return db.scalars(
        select(Semester).order_by(Semester.academic_year.desc(), Semester.season.desc())
    ).all()


@router.get("/{semester_id}", response_model=SemesterOut)
def semester(semester_id: Identifier, db: DB):
    return require(db, Semester, semester_id)


@router.patch("/{semester_id}", response_model=SemesterOut)
def edit(semester_id: Identifier, data: SemesterPatch, db: DB):
    term = editable(db, semester_id)
    changed = any(
        getattr(term, key) != getattr(data, key)
        for key in data.model_fields_set & {"academic_year", "season"}
    )
    if changed and (
        term.source_id or db.scalar(select(Semester.id).where(Semester.source_id == term.id))
    ):
        raise HTTPException(409, "Нельзя менять год или сезон после переноса")
    first, last = db.execute(
        select(func.min(Lesson.date), func.max(Lesson.date)).where(
            Lesson.semester_id == semester_id
        )
    ).one()
    for field in data.model_fields_set:
        setattr(term, field, getattr(data, field))
    validate_dates(term)
    if first and (
        (term.starts_on and first < term.starts_on) or (term.ends_on and last > term.ends_on)
    ):
        raise HTTPException(409, "За пределами этих дат есть занятия")
    db.flush()
    return term


@router.put("/{semester_id}/current", response_model=SemesterOut)
def current(semester_id: Identifier, db: DB):
    term = editable(db, semester_id)
    db.execute(
        update(Semester)
        .where(Semester.is_current, Semester.id != semester_id)
        .values(is_current=False)
    )
    term.is_current = True
    db.flush()
    return term


@router.post("/{semester_id}/finish", response_model=SemesterOut)
def finish(semester_id: Identifier, db: DB):
    term = editable(db, semester_id)
    term.is_current = False
    term.state = "finished"
    term.review_state = "pending"
    return term


@router.post("/{semester_id}/archive", response_model=SemesterOut)
def archive(semester_id: Identifier, db: DB):
    term = require(db, Semester, semester_id)
    if term.state != "finished":
        raise HTTPException(409, "Сначала завершите семестр")
    term.state = "archived"
    return term


@router.get("/{semester_id}/settings", response_model=SettingsOut)
def settings(semester_id: Identifier, db: DB):
    return require(db, Settings, semester_id)


@router.patch("/{semester_id}/settings", response_model=SettingsOut)
def change_settings(semester_id: Identifier, data: Options, db: DB):
    editable(db, semester_id)
    config = settings(semester_id, db)
    for field in data.model_fields_set:
        setattr(config, field, getattr(data, field))
    return config


@router.get("/{semester_id}/review")
def questions(semester_id: Identifier, db: DB) -> Questions:
    return Questions(state=semester(semester_id, db).review_state, questions=QUESTIONS)


@router.put("/{semester_id}/review")
def review(semester_id: Identifier, data: Review, db: DB) -> Questions:
    semester(semester_id, db).review_state = data.state
    return questions(semester_id, db)


@router.post("/{semester_id}/transfer")
def transfer(semester_id: Identifier, data: Transfer, db: DB) -> Transferred:
    target = editable(db, semester_id)
    source = require(db, Semester, data.source_id)
    if target.source_id is not None:
        raise HTTPException(409, "Список уже перенесён")
    annual = source.season == "spring"
    if target.academic_year != source.academic_year + int(annual) or target.season == source.season:
        raise HTTPException(409, "Перенос возможен только в следующий семестр")
    if annual and not data.confirm_promotion:
        raise HTTPException(409, "Подтвердите повышение курса")
    roster = db.scalars(
        select(Enrollment).where(
            Enrollment.semester_id == source.id,
            Enrollment.status == "active",
            Enrollment.archived.is_(False),
        )
    ).all()
    present = set(
        db.scalars(select(Enrollment.student_id).where(Enrollment.semester_id == semester_id))
    )
    overrides = {o.student_id: o for o in data.overrides}
    eligible = {row.student_id for row in roster} - present
    if len(overrides) != len(data.overrides) or not overrides.keys() <= eligible:
        raise HTTPException(422, "Проверьте исключения из правил переноса")
    if not eligible:
        raise HTTPException(409, "Нет новых активных записей для переноса")
    pending = 0
    for row in roster:
        if row.student_id in present:
            continue
        new = Enrollment(
            student_id=row.student_id,
            semester_id=target.id,
            institute=row.institute,
            group=row.group,
            course=row.course,
            needs_review=row.needs_review,
        )
        if override := overrides.get(row.student_id):
            place(db, new, override.group, override.course, override.institute)
            new.needs_review = False
        elif annual:
            group = promote(row.group, row.course)
            if group is None:
                raise HTTPException(
                    409,
                    f"Укажите группу и курс вручную для student_id={row.student_id} в overrides",
                )
            new.course += 1
            new.group = group
        pending += int(new.needs_review)
        db.add(new)
    target.source_id = source.id
    target.review_state = "pending"
    db.flush()
    return Transferred(
        transferred=len(eligible),
        already_enrolled=len(roster) - len(eligible),
        needs_review=pending,
    )
