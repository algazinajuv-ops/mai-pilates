import pytest

from app.database import transaction
from app.models import Settings


@pytest.fixture
def journal(client, term):
    for name in ("А", "Б"):
        assert (
            client.post(
                "/students",
                json={"semester_id": term, "full_name": "Пример " + name, "group": "М3О-204БВ"},
            ).status_code
            == 201
        )
    for _ in range(2):
        assert (
            client.post("/lessons", json={"semester_id": term, "date": "2027-02-01"}).status_code
            == 201
        )
    return client


def test_marks(journal):
    assert len(journal.get("/lessons?semester_id=1").json()) == 2
    path = "/lessons/1/attendance/1"
    for points in (1, 1, 2):
        assert journal.put(path, json={"points": points}).json()["points"] == points
    assert journal.put("/lessons/2/attendance/1", json={"points": 1}).status_code == 200
    assert len(journal.get("/students/1/attendance").json()) == 2
    row = journal.get("/students/1").json()["enrollments"][0]
    assert (row["actual_visits"], row["earned_visits"], row["missing"]) == (2, 3, 7)
    assert journal.delete(path).status_code == 204
    assert journal.delete(path).status_code == 204
    assert journal.get("/lessons/1/attendance").json() == []
    assert journal.get("/students/1/attendance?semester_id=1").json()[0]["lesson_id"] == 2
    for invalid in [0, -1, 3, True]:
        assert journal.put(path, json={"points": invalid}).status_code == 422


def test_batch_atomic(journal, engine):
    path = "/lessons/1/attendance"
    one = {"enrollment_id": 1, "points": 1}
    two = {"enrollment_id": 2, "points": 2}
    assert journal.put(path, json={"marks": [one, one]}).status_code == 422
    with transaction(engine) as db:
        db.get(Settings, 1).allow_double = False
    assert journal.put(path, json={"marks": [one, two]}).status_code == 409
    assert journal.get(path).json() == []
    two["points"] = 1
    assert len(journal.put(path, json={"marks": [one, two]}).json()) == 2
    two["points"] = 0
    assert len(journal.put(path, json={"marks": [two]}).json()) == 1
    journal.patch("/enrollments/2", json={"status": "inactive"})
    assert journal.put(path + "/2", json={"points": 1}).status_code == 409
    assert journal.put(path + "/99", json={"points": 1}).status_code == 409
    journal.patch("/enrollments/2", json={"status": "active"})
    assert journal.put(path + "/2", json={"points": 1}).status_code == 200
