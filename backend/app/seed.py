"""One-time loader for the cleaned autumn workbook. No HTTP entry point."""

import argparse
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import Engine, select

from app.config import database_path
from app.database import make_engine, transaction
from app.lock import exclusive
from app.models import Enrollment, Institute, Semester, Settings, Student
from app.services.groups import group_key, name_key, parse_group

EXPECTED = {1: 60, 2: 139, 3: 102}


@dataclass(frozen=True)
class Entry:
    name: str
    group: str
    course: int
    institute: str | None
    review: bool


def extract(path: Path) -> list[Entry]:
    records = []
    seen = set()
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        for course in EXPECTED:
            sheet = book[f"{course} курс"]
            rows = sheet.iter_rows(max_col=2, values_only=True)
            if [str(v).strip().upper() for v in next(rows)] != ["ФАМИЛИЯ", "ГРУППА"]:
                raise ValueError(f"Курс {course}. Заголовки изменились")
            for row, (name, raw) in enumerate(rows, 2):
                if not any(str(v or "").strip() for v in (name, raw)):
                    continue
                where = f"Курс {course}, строка {row}"
                if not all(isinstance(v, str) and v.strip() for v in (name, raw)):
                    raise ValueError(f"{where}. Неполная строка")
                # A transfer remark after the identifier is not part of the group.
                group = re.split(r"\s+перешла\s+в\s+", raw, maxsplit=1, flags=re.I)[0]
                parsed = parse_group(group)
                key = name_key(name), group_key(group)
                if key in seen:
                    raise ValueError(f"{where}. Повтор имени и группы")
                seen.add(key)
                review = (
                    parsed is None
                    or parsed.course != course
                    or group != raw
                    or len(name.split()) < 2
                    or parsed.program.upper() not in ("БВ", "БВК")
                )
                records.append(
                    Entry(name, group, course, parsed.institute if parsed else None, review)
                )
    finally:
        book.close()
    return records


def populate(engine: Engine, records: list[Entry]) -> None:
    if len({(name_key(row.name), group_key(row.group)) for row in records}) != len(records):
        raise ValueError("Повтор имени и группы")
    if Counter(r.course for r in records) != EXPECTED:
        raise ValueError("Количество записей по курсам не совпадает с контрольными значениями")
    with transaction(engine) as db:
        if db.scalar(select(Student.id).limit(1)) or db.scalar(select(Semester.id).limit(1)):
            raise ValueError("Загрузка возможна только в пустой журнал")
        term = Semester(academic_year=2026, season="spring", is_current=True)
        db.add(term)
        for code in sorted({r.institute for r in records if r.institute}):
            db.add(Institute(code=code))
        students = [Student(full_name=r.name, name_key=name_key(r.name)) for r in records]
        db.add_all(students)
        db.flush()
        db.add(Settings(semester_id=term.id))
        for student, record in zip(students, records, strict=True):
            db.add(
                Enrollment(
                    student_id=student.id,
                    semester_id=term.id,
                    course=record.course,
                    group=record.group,
                    institute=record.institute,
                    needs_review=record.review,
                )
            )


def main():
    parser = argparse.ArgumentParser(description="Начальный список на весну 2026/27")
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--check", action="store_true", help="Проверка без записи")
    args = parser.parse_args()
    try:
        records = extract(args.workbook)
        counts = Counter(r.course for r in records)
        print(
            f"Всего {len(records)}, по курсам {dict(counts)}, проверить {sum(r.review for r in records)}, без института {sum(r.institute is None for r in records)}"
        )
        if counts != EXPECTED:
            raise ValueError("Не совпадают контрольные количества")
        if not args.check:
            with exclusive(database_path()):
                engine = make_engine(database_path())
                try:
                    populate(engine, records)
                finally:
                    engine.dispose()
            print("Список сохранён")
    except (ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
