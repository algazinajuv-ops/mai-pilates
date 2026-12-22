def test_student_workflow(client, term):
    data = {"semester_id": term, "full_name": "Учебная Альфа", "group": "М8О-104-БВ-26"}
    response = client.post("/students", json=data)
    assert response.status_code == 201
    row = response.json()
    assert row["missing"] == row["required_visits"] == 20
    assert row["earned_visits"] == row["actual_visits"] == 0
    assert client.post("/students", json=data).status_code == 409
    assert (
        client.post("/students", json={**data, "group": "М30-204БВ"}).json()["required_visits"]
        == 10
    )
    assert client.get(
        "/students",
        params={
            "semester_id": term,
            "q": "УЧЕБ",
            "course": 1,
            "institute": "8",
            "group": "М80-104БВ-26",
        },
    ).json() == [row]
    assert client.get("/students", params={"semester_id": term, "q": "%"}).json() == []
    assert client.get("/institutes").json() == ["3", "8"]
    assert client.get("/students/1").json()["enrollments"] == [row]
    assert (
        client.patch("/students/1", json={"full_name": "Учебная Бета"}).json()["full_name"]
        == "Учебная Бета"
    )
    changes = {"notes": "Проверить", "status": "inactive", "archived": True}
    updated = client.patch("/enrollments/1", json=changes).json()
    assert changes.items() <= updated.items()
    restored = client.patch(
        "/enrollments/1", json={"archived": False, "status": "active", "group": "М10-203БВ"}
    ).json()
    assert not restored["archived"] and restored["status"] == "active"
    assert restored["course"] == 2 and restored["notes"] == "Проверить"
    assert (
        client.post(
            "/enrollments", json={"semester_id": term, "student_id": 1, "group": "М10-203БВ"}
        ).status_code
        == 409
    )
    for value in ("passed", "failed", None):
        row = client.put("/enrollments/1/result", json={"result": value}).json()
        assert row["result"] == value and not row["met"]


def test_manual_and_validation(client, term):
    data = {"semester_id": term, "full_name": "Тест", "group": "особая"}
    assert client.post("/students", json=data).status_code == 422
    assert client.get("/groups/parse", params={"group": "!"}).status_code == 422
    assert client.get("/groups/parse", params={"group": "М140-207БВ"}).json()["institute"] == "14"
    row = client.post("/students", json={**data, "institute": "МИО", "course": 1}).json()
    assert row["student_id"] == 1
    assert client.patch("/enrollments/1", json={"course": None}).status_code == 422
    assert client.get("/students/55").status_code == 404
    response = client.post("/students", json={**data, "full_name": "  "})
    assert response.status_code == 422 and set(response.json()) == {"detail"}


def test_local(client):
    assert client.get("/students/999999999999999999999").status_code == 422
    assert client.get("/students?semester_id=999999999999999999999").status_code == 422
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health", headers={"Origin": "https://external.example"}).status_code == 403
    assert client.get("/health", headers={"Host": "external.example"}).status_code == 403
    assert (
        client.get("/health", headers={"Origin": "http://localhost:5173"}).headers[
            "access-control-allow-origin"
        ]
        == "http://localhost:5173"
    )
    assert client.get("/openapi.json").json()["paths"]["/students"]
    html = client.get("/docs").text
    for filename in ["swagger-ui.css", "swagger-ui-bundle.js", "favicon.png"]:
        path = "/static/" + filename
        assert path in html and client.get(path).status_code == 200
