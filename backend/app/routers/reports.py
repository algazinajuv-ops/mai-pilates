from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.common import DB, require
from app.models import Semester, Settings
from app.schemas import Filters, Identifier, InstituteCode, Output, Row
from app.services.reports import warning_start, workbook
from app.services.roster import records

router = APIRouter(tags=["Предупреждения и отчёты"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Warnings(Output):
    active: bool
    starts_on: date | None
    items: list[Row]


def today() -> date:
    return date.today()


@router.get("/warnings")
def warnings(
    semester_id: Identifier,
    db: DB,
    now: Annotated[date, Depends(today)],
    institute: InstituteCode | None = None,
    order: Literal["asc", "desc"] = "desc",
) -> Warnings:
    term = require(db, Semester, semester_id)
    settings = require(db, Settings, semester_id)
    start = warning_start(term.ends_on, settings.warning_months) if term.ends_on else None
    active = bool(
        start
        and term.state == "open"
        and start <= now <= term.ends_on
        and (term.starts_on is None or term.starts_on <= now)
    )
    rows = []
    if active:
        filters = Filters(
            semester_id=semester_id, institute=institute, met=False, status="active", archived=False
        )
        rows = sorted(records(db, filters), key=lambda row: row.missing, reverse=order == "desc")
    return Warnings(active=active, starts_on=start, items=rows)


@router.get("/reports")
def report(db: DB, filters: Annotated[Filters, Query()]) -> list[Row]:
    return records(db, filters)


@router.get(
    "/reports.xlsx",
    response_class=Response,
    responses={200: {"content": {XLSX: {"schema": {"type": "string", "format": "binary"}}}}},
)
def export(db: DB, filters: Annotated[Filters, Query()]) -> Response:
    term = require(db, Semester, filters.semester_id)
    content = workbook(records(db, filters), term.academic_year, term.season)
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="pilates-{term.id}.xlsx"'},
    )
