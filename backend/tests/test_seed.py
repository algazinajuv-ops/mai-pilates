import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app import seed
from app.database import transaction
from app.models import Attendance, Enrollment, Student
from app.services.groups import parse_group, promote


@pytest.mark.parametrize(
    "group,code,course",
    [
        ("М8О-104-БВ-26", "8", 1),
        ("М10-117БВ", "1", 1),
        ("М3О-204БВ", "3", 2),
        ("М140-207БВ", "14", 2),
        (" М 30- 325 БВк ", "3", 3),
        ("МИ0 302БВ", "МИО", 3),
        ("Т11О-203БВ", "11", 2),
    ],
)
def test_formats(group, code, course):
    info = parse_group(group)
    assert (info.institute, info.course) == (code, course)
    assert parse_group(promote(group, course)).course == course + 1


def test_invalid():
    assert parse_group("123") is None
    assert promote("М8О-104-БВ-26", 2) is None
    assert promote("М8О-104-БВ-26", 1) == "М8О-204-БВ-26"


def test_seed(tmp_path, engine, monkeypatch):
    book = Workbook()
    sheet = book.active
    sheet.title = "1 курс"
    sheet.append(["Фамилия", "Группа", "Зачёт"])
    sheet.append([" Пример А ", "М80-103БВ ", "да"])
    sheet.append([])
    sheet.append(["пример  а", "М8О-103БВ", "нет"])
    book.create_sheet("Проверка").append(["Лишняя", "М10-101БВ"])
    file = tmp_path / "test.xlsx"
    book.save(file)
    monkeypatch.setattr(seed, "EXPECTED", {1: 2})
    with pytest.raises(ValueError, match="Повтор"):
        seed.extract(file)
    sheet["B4"] = "М80-104БВ перешла в 105"
    book.save(file)
    rows = seed.extract(file)
    with pytest.raises(ValueError, match="Повтор"):
        seed.populate(engine, [rows[0], rows[0]])
    with pytest.raises(ValueError):
        seed.populate(engine, rows[:1])
    seed.populate(engine, rows)
    with pytest.raises(ValueError, match="пустой"):
        seed.populate(engine, rows)
    with transaction(engine) as db:
        assert len(db.scalars(select(Student)).all()) == 2
        assert db.get(Student, 1).full_name == " Пример А "
        assert db.get(Enrollment, 1).group == "М80-103БВ "
        assert db.get(Enrollment, 2).group == "М80-104БВ"
        assert db.get(Enrollment, 2).needs_review
        assert db.scalar(select(Attendance)) is None
