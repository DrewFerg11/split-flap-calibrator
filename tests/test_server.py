import http.client
import json
import threading
import time

import cv2
import numpy as np
import pytest

from split_flap_calibrator.server import Service, make_server
from split_flap_calibrator.sim import WORDS, SimBoard

OLD = 8142


class Page:
    """Does what page.js does: waits for news, sends the pictures that are asked for."""

    def __init__(self, port, owner="page"):
        self.port, self.owner = port, owner

    def call(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        data = body if body is None or isinstance(body, bytes) else json.dumps(body)
        connection.request(method, path, data, {"X-Sfcal": "1"} | headers)
        reply = connection.getresponse()
        content = reply.read()
        connection.close()
        return reply.status, json.loads(content) if reply.headers["Content-Type"] == "application/json" else content

    def start(self, command, modules):
        return self.call("POST", "/api/start", {"command": command, "modules": modules, "owner": self.owner})

    def follow(self, each=lambda state: None):
        """Send pictures until the run is over. Gives the last state."""
        seen, sent = "", 0
        while True:
            _, state = self.call("GET", f"/api/state?seen={seen}" if seen != "" else "/api/state")
            seen = state["version"]
            if not state["running"]:
                return state
            each(state)
            if state["wanted"] and state["wanted"] != sent:
                sent = state["wanted"]
                picture = self.call("GET", "/api/demo.jpg")[1]
                self.call("POST", f"/api/picture?owner={self.owner}&number={sent}", picture)


@pytest.fixture
def serve(tmp_path):
    servers = []

    def make(demo=None, names=()):
        service = Service(tmp_path / "data", demo)
        server = make_server(service, port=0, names=names)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return Page(server.server_address[1]), service

    yield make
    for server in servers:
        server.shutdown()
        server.server_close()


def test_calibrate_and_undo_from_the_page(serve):
    board = SimBoard(0)
    page, _ = serve(board)
    _, answer = page.call("POST", "/api/connect", {})
    assert answer["modules"][8] == {"address": 9, "row": 3, "column": 3} and not answer["undo"]
    assert page.start("calibrate", [9]) == (200, {})
    doing = set()
    state = page.follow(lambda state: doing.add(state["doing"]))
    assert state["error"] is None and "Proving: Watching flaps fall near flap 24" in doing
    (module,) = state["result"]["modules"]
    assert module["change"]["saved"] and module["early"] == pytest.approx(board.early[9], abs=0.06)
    x, y, width, height = board.window(9)
    assert module["box"] == pytest.approx([x, y, width, height], abs=8)  # the whole flap, not only what changed
    assert board.saved[9]["foff"] == module["change"]["new"]
    assert page.call("POST", "/api/undo", {})[1]["modules"][0]["address"] == 9
    assert board.saved[9]["foff"] == OLD


@pytest.mark.parametrize("closing", [False, True])
def test_stop_puts_unproven_offsets_back(serve, closing):
    """Also when the whole program is closed in the middle of a run."""
    board = SimBoard(0)
    page, service = serve(board)
    page.start("calibrate", [9])
    saved = []

    def stop(state):
        if state["doing"].startswith("Proving") and not saved:
            saved.append(board.saved[9]["foff"])
            if closing:
                service.runner.finish()
                saved.append(board.saved[9]["foff"])
            else:
                page.call("POST", "/api/stop")

    state = page.follow(stop)
    assert saved[0] != OLD and saved[1:] == [OLD] * closing and board.saved[9]["foff"] == OLD
    assert state["error"].startswith("Stopped") and state["result"] is None


def test_a_page_that_sends_no_pictures_ends_the_run(serve):
    page, service = serve(SimBoard())
    service.runner.patience = 0.3
    page.start("measure", [1])
    assert page.start("measure", [1])[0] == 400  # one at a time
    other = Page(page.port, "another page")
    time.sleep(0.1)
    picture = page.call("GET", "/api/demo.jpg")[1]
    assert other.call("POST", "/api/picture?owner=other&number=1", picture)[1] == {"used": False}
    assert page.call("POST", "/api/picture?owner=page&number=7", picture)[1] == {"used": False}
    service.runner.thread.join(5)
    _, state = page.call("GET", "/api/state")
    assert not state["running"] and state["error"].startswith("no pictures from the page")
    assert page.start("measure", [1])[0] == 200


def test_a_late_picture_never_counts_for_the_next_run(serve, monkeypatch):
    page, service = serve(SimBoard(0))
    runner, decode = service.runner, cv2.imdecode
    decoding, go_on, taken = threading.Event(), threading.Event(), []

    def slow(*args):
        decoding.set()
        go_on.wait(10)
        return decode(*args)

    def wanted():
        page.start("measure", [9])
        with runner.news:
            assert runner.news.wait_for(lambda: runner.state["wanted"], 10)
            return runner.state["wanted"]

    monkeypatch.setattr(cv2, "imdecode", slow)
    old, data = wanted(), cv2.imencode(".jpg", np.zeros((90, 160, 3), np.uint8))[1].tobytes()
    late = threading.Thread(target=lambda: taken.append(runner.deliver(page.owner, old, data)))
    late.start()
    assert decoding.wait(5)
    runner.finish(10)
    new = wanted()
    go_on.set()
    late.join(5)
    assert taken == [False] and new != old and runner.arrived is None
    runner.finish(10)


def test_undo_and_a_run_never_mix(serve):
    board = SimBoard(0)
    page, service = serve(board)
    page.start("calibrate", [9])
    page.follow()
    new = board.saved[9]["foff"]
    page.start("measure", [1])
    status, answer = page.call("POST", "/api/undo", {})
    assert status == 400 and "busy" in answer["error"] and board.saved[9]["foff"] == new
    page.call("POST", "/api/stop")
    page.follow()

    uid, asked, go_on = board.uid, threading.Event(), threading.Event()

    def slow(address, missing=None):
        asked.set()
        go_on.wait(5)
        return uid(address, missing)

    board.uid = slow
    undoing = threading.Thread(target=page.call, args=("POST", "/api/undo", {}))
    undoing.start()
    assert asked.wait(5)
    status, answer = page.start("calibrate", [9])
    go_on.set()
    undoing.join(5)
    assert status == 400 and "busy" in answer["error"]
    assert board.saved[9]["foff"] == OLD and not service.runner.look()[1]["running"]


def test_measuring_without_a_flap_list(serve, monkeypatch):
    board = SimBoard(0)
    monkeypatch.setattr(board, "demo_drums", list)
    page, _ = serve(board)
    page.start("measure", [9])
    state = page.follow()
    (module,) = state["result"]["modules"]
    assert state["error"] is None and not state["result"]["flaps_known"] and not module["recognized"]
    assert module["box"] and module["early"] == pytest.approx(board.early[9] % 1, abs=0.06)  # the part of a flap


@pytest.mark.parametrize(
    ("method", "headers", "status"),
    [
        ("GET", {"Host": "evil.example"}, 403),
        ("GET", {"Host": "localhost:1234"}, 200),
        ("GET", {"Host": "calibrator.home"}, 200),
        ("POST", {"X-Sfcal": ""}, 403),
        ("POST", {"Origin": "http://evil.example"}, 403),
        ("POST", {"Host": "localhost:1", "Origin": "http://localhost:1"}, 200),
    ],
)
def test_only_the_page_itself_can_give_commands(serve, method, headers, status):
    page, _ = serve(SimBoard(), names=["Calibrator.home"])
    assert page.call(method, "/api/stop" if method == "POST" else "/api/about", **headers)[0] == status


def flap_list(words=WORDS):
    texts = [{"kind": "blank"}] + [{"kind": "text", "text": word} for word in words]
    return {"drums": {"name": texts}}


def test_a_flap_list_is_kept_and_a_bad_one_changes_nothing(serve):
    page, service = serve()
    assert page.start("calibrate", [1]) == (
        400,
        {"error": "choose the app's flap list first, to know what every flap should show"},
    )
    status, flaps = page.call("POST", "/api/flaps", {"list": flap_list(), "outlines": {}})
    assert status == 200 and flaps["drums"] == ["name"]
    for bad in (
        {"list": {"drums": {}}},
        {"list": flap_list(), "outlines": {"../../x": {}}},
        {"list": flap_list(), "outlines": {"name": {"flaps": 3}}},
        {"list": "x"},
        [],
    ):
        status, answer = page.call("POST", "/api/flaps", bad)
        assert status == 400 and "error" in answer
    assert len(service.drums()[0].flaps) == 52
    assert [f.name for f in service.folder.iterdir()] == ["flap-sets.json"]


def test_other_mistakes(serve):
    page, _ = serve()
    assert page.call("POST", "/api/undo", {}) == (404, {"error": "there is nothing to undo"})
    assert page.call("POST", "/api/connect", {"controller": "nonsense"})[0] == 502
    assert page.call("POST", "/api/start", {"command": "measure", "modules": [], "owner": "page"})[0] == 400
    assert page.call("POST", "/api/start", {"modules": "x"})[0] == 400
    assert page.call("POST", "/api/start", b"not json")[0] == 400
    assert page.call("GET", "/api/demo.jpg")[0] == 404 and page.call("GET", "/../cli.py")[0] == 404
    status, content = page.call("GET", "/")
    assert status == 200 and b"<title>Split-flap calibrator</title>" in content
