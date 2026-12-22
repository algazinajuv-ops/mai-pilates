from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.routers.reports import today
from app.services.reports import warning_start


@pytest.fixture
def roster(client, term):
    for name, group in [("=1+2", "М30-203БВ"), ("Пример", "М8О-101БВ"), ("Тест", "М30-104БВ")]:
        client.post("/students", json={"semester_id": term, "full_name": name, "group": group})
    client.patch("/enrollments/1", json={"notes": "Скрытая заметка"})
    client.put("/enrollments/1/result", json={"result": "failed"})
    client.post("/lessons", json={"semester_id": term, "date": "2027-03-10"})
    client.put("/lessons/1/attendance/1", json={"points": 2})
    return client


def test_warning_window(roster):
    assert warning_start(date(2028, 3, 31), 1) == date(2028, 2, 29)
    assert warning_start(date(2027, 1, 1), 2) == date(2026, 11, 1)
    path = "/warnings?semester_id=1"
    assert roster.get(path).json() == {"active": False, "starts_on": None, "items": []}
    roster.patch("/semesters/1", json={"ends_on": "2027-03-31"})

    def on(day):
        roster.app.dependency_overrides[today] = lambda: date.fromisoformat(day)
        return roster.get(path).json()

    assert not on("2027-02-27")["active"]
    data = on("2027-02-28")
    assert data["active"] and data["starts_on"] == "2027-02-28"
    assert [r["missing"] for r in data["items"]] == [20, 20, 8]
    assert [r["missing"] for r in roster.get(path + "&institute=3&order=asc").json()["items"]] == [
        8,
        20,
    ]
    roster.patch("/enrollments/2", json={"archived": True})
    roster.patch("/semesters/1/settings", json={"senior": 1, "warning_months": 0})
    assert not on("2027-03-30")["active"]
    assert len(on("2027-03-31")["items"]) == 1
    assert not on("2027-04-01")["active"]


def test_reports(roster):
    path = "/reports?semester_id=1"
    assert len(roster.get(path).json()) == 3
    assert len(roster.get(path + "&result=unset").json()) == 2
    roster.patch("/semesters/1/settings", json={"senior": 1})
    params = {
        "semester_id": 1,
        "institute": "3",
        "group": "М3О-203БВ",
        "course": 2,
        "met": True,
        "result": "failed",
    }
    (row,) = roster.get("/reports", params=params).json()
    assert row["missing"] == 0 and row["earned_visits"] == 2
    assert "notes" not in row
    result = roster.get("/reports.xlsx", params=params)
    assert "spreadsheetml" in result.headers["content-type"]
    sheet = load_workbook(BytesIO(result.content)).active
    assert sheet.max_row == 3
    assert sheet["A3"].value == "=1+2" and sheet["A3"].data_type == "s"
    assert sheet["F3"].value == 2 and sheet["J3"].value == "Незачёт"
    assert "Скрытая заметка" not in str(list(sheet.values))
