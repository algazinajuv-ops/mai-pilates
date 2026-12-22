def create(client, year, season):
    response = client.post("/semesters", json={"academic_year": year, "season": season})
    assert response.status_code == 201
    return response.json()["id"]


def test_transfer_and_history(client):
    autumn = create(client, 2026, "autumn")
    spring = create(client, 2026, "spring")
    next_year = create(client, 2027, "autumn")
    for term in (spring, autumn):
        assert client.put(f"/semesters/{term}/current").json()["is_current"]
    assert sum(t["is_current"] for t in client.get("/semesters").json()) == 1
    for name in ("Тест А", "Тест Б", "Тест В"):
        client.post(
            "/students", json={"semester_id": autumn, "group": "М8О-104-БВ-26", "full_name": name}
        )
    client.patch("/enrollments/2", json={"status": "inactive"})
    client.patch("/enrollments/3", json={"archived": True})
    client.put("/enrollments/1/result", json={"result": "passed"})
    client.post("/lessons", json={"semester_id": autumn, "date": "2026-10-10"})
    client.put("/lessons/1/attendance/1", json={"points": 2})
    assert client.post("/semesters/1/archive").status_code == 409
    assert client.post("/semesters/1/finish").json()["review_state"] == "pending"
    assert client.post("/semesters/1/archive").json()["state"] == "archived"
    assert client.delete("/lessons/1/attendance/1").status_code == 409
    assert client.patch("/enrollments/1", json={"course": 3}).status_code == 409
    assert (
        client.post("/semesters/2/transfer", json={"source_id": autumn}).json()["transferred"] == 1
    )
    path = f"/semesters/{next_year}/transfer"
    assert client.post(path, json={"source_id": spring}).status_code == 409
    data = {"source_id": spring, "confirm_promotion": True}
    assert client.post(path, json=data).status_code == 200
    assert client.post(path, json=data).status_code == 409
    assert client.patch("/semesters/2", json={"academic_year": 2025}).status_code == 409
    old, current, new = client.get("/students/1").json()["enrollments"]
    assert old["result"] == "passed" and old["earned_visits"] == 2
    assert current["result"] is None and current["actual_visits"] == 0
    assert old["group"] == current["group"] == "М8О-104-БВ-26"
    assert new["course"] == 2 and new["group"] == "М8О-204-БВ-26"
    assert len(client.get("/students/1/attendance").json()) == 1
    assert (
        client.post(
            "/enrollments", json={"student_id": 2, "semester_id": spring, "group": "М8О-104-БВ-26"}
        ).status_code
        == 201
    )


def test_transfer_exception(client, term):
    create(client, 2027, "autumn")
    for group in ("М40-201БВ", "особая"):
        client.post(
            "/students",
            json={
                "full_name": "Пример",
                "group": group,
                "institute": "4",
                "course": 2,
                "semester_id": term,
            },
        )
    data = {"source_id": term, "confirm_promotion": True}
    path = "/semesters/2/transfer"
    assert client.post(path, json=data).status_code == 409
    assert client.get("/students?semester_id=2").json() == []
    data["overrides"] = [{"student_id": 2, "course": 2, "group": "особая", "institute": "4"}]
    assert client.post(path, json=data).json()["transferred"] == 2
    assert client.get("/students/2").json()["enrollments"][-1]["course"] == 2


def test_review_and_dates(client, term):
    path = f"/semesters/{term}"
    assert len(client.get(path + "/review").json()["questions"]) == 5
    for state in ("deferred", "done"):
        assert client.put(path + "/review", json={"state": state}).json()["state"] == state
    assert (
        client.patch(path, json={"starts_on": "2027-02-01", "ends_on": "2027-01-31"}).status_code
        == 422
    )
    assert (
        client.patch(path, json={"starts_on": "2027-02-01", "ends_on": "2027-06-30"}).status_code
        == 200
    )
    for day, code in [("2026-12-01", 422), ("2027-06-30", 201)]:
        assert client.post("/lessons", json={"semester_id": term, "date": day}).status_code == code
    assert client.patch(path, json={"ends_on": "2027-06-29"}).status_code == 409
    assert (
        client.patch(path + "/settings", json={"first_year": 5, "allow_double": False}).status_code
        == 200
    )
    assert client.get(path + "/settings").json()["first_year"] == 5
    assert client.patch(path + "/settings", json={"senior": -1}).status_code == 422
    assert (
        client.post("/semesters", json={"academic_year": 2026, "season": "spring"}).status_code
        == 409
    )
