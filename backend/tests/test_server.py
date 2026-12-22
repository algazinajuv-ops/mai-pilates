"""Exercise an actual loopback socket with a disposable database."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from socket import socket
from threading import Thread
from time import monotonic, sleep
from urllib.request import ProxyHandler, Request, build_opener

import uvicorn

from app.main import create_app


@contextmanager
def serve(path):
    with socket() as listener:
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(create_app(path), log_level="error", access_log=False)
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.01)
            assert server.started
            yield url
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def request(url, method="GET", data=None):
    body = json.dumps(data).encode() if data else None
    call = Request(url, data=body, headers={"Content-Type": "application/json"}, method=method)
    with build_opener(ProxyHandler({})).open(call, timeout=10) as response:
        return json.load(response)


def test_loopback_and_restart(db_path, term):
    with serve(db_path) as url:
        assert request(url + "/health") == {"status": "ok"}
        assert "/warnings" in request(url + "/openapi.json")["paths"]
        request(
            url + "/students",
            "POST",
            {"semester_id": term, "full_name": "Пример Тест", "group": "М3О-204БВ"},
        )
        request(url + "/lessons", "POST", {"semester_id": term, "date": "2027-03-01"})
        path = url + "/lessons/1/attendance/1"
        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(request, path, "PUT", {"points": 2}) for _ in range(4)]
            assert all(job.result()["points"] == 2 for job in jobs)
    with serve(db_path) as url:
        (row,) = request(url + "/reports?semester_id=1")
        assert (row["actual_visits"], row["earned_visits"]) == (1, 2)
