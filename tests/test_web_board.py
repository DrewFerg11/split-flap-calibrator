import http.client
import time

import pytest

from controller import Controller
from split_flap_calibrator.board import BoardError, Settings
from split_flap_calibrator.cli import main
from split_flap_calibrator.measure import wait_idle
from split_flap_calibrator.offsets import calibrate, undo
from split_flap_calibrator.sim import SimBoard, demo_drums
from split_flap_calibrator.web_board import WebBoard


@pytest.fixture
def controller():
    made = []

    def make(**options):
        made.append(Controller(SimBoard(0), **options))
        return made[-1]

    yield make
    for one in made:
        one.close()


def test_calibrate_and_undo_over_the_network(controller, tmp_path):
    display = controller()
    board = WebBoard(display.url, may_save=True)
    _, changes, _, file = calibrate(board, display.board, [2, 9], demo_drums(), tmp_path, lambda text: None)
    assert [c.result for c in changes] == ["saved"] * 2
    assert changes[1].before == pytest.approx(display.board.early[9], abs=0.06)
    assert display.board.saved[9]["foff"] == changes[1].new and display.board.saved[9]["lead"] == 8
    undo(board, file)
    assert [display.board.saved[a]["foff"] for a in (2, 9)] == [8142] * 2


def test_an_old_status_is_not_mistaken_for_a_finished_move(controller):
    display = controller(renew=0.4, moving=0.3)
    board = WebBoard(display.url)
    board.move(1, "home")
    wait_idle(board, [1])
    start = board.status(1).count
    for turns in (1, 2):
        board.move(1, "go 500")
        assert wait_idle(board, [1])[1].count == pytest.approx(start + 500 * turns, abs=10)


def test_more_commands_than_the_controller_queues(controller):
    display = controller()
    board = WebBoard(display.url)
    for address in range(1, 10):
        board.move(address, "home")
    assert len(wait_idle(board, range(1, 10))) == 9
    assert display.board.commands == ["home"] * 9


def test_reading(controller):
    board = WebBoard(controller().url)
    assert board.settings(3) == Settings(10856, 52, 8142)
    assert board.uid(3) == "00000003-00000000-00000000" and board.uid(12, missing=None) is None
    assert board.status(3).flap is None  # not homed yet
    with pytest.raises(BoardError):
        board.uid(12)


@pytest.mark.parametrize(("may_save", "name"), [(False, "foff"), (True, "cpr")])
def test_saving_needs_permission_and_a_known_setting(controller, may_save, name):
    display = controller()
    with pytest.raises(ValueError):
        WebBoard(display.url, may_save=may_save).save_setting(1, name, 3)
    assert [method for method, _, _ in display.requests] == ["GET"]


def test_only_moves_are_sent(controller):
    board = WebBoard(controller().url)
    for command in ("forget", "test", "go 5; home", "set foff 3", "go -5"):
        with pytest.raises(ValueError):
            board.move(1, command)


def test_admin_password(controller):
    display = controller(password="secret password")
    with pytest.raises(BoardError, match="SFCAL_PASSWORD"):
        WebBoard(display.url).move(1, "home")
    board = WebBoard(display.url, "secret password")
    board.move(1, "home")
    assert wait_idle(board, [1])


def test_a_controller_without_nudges_is_refused(controller, capsys, monkeypatch):
    display = controller(nudge=False)
    monkeypatch.setattr("split_flap_calibrator.camera.Camera", None)  # it doesn't get that far
    assert main(["measure", "--port", display.url, "--modules", "1"]) == 1
    assert "update the controller" in capsys.readouterr().err
    assert display.board.commands == []


def test_a_module_that_is_missing(controller):
    board = WebBoard(controller().url)
    board.move(12, "home")
    with pytest.raises(BoardError, match="module 12: No module reply"):
        board.status(1)


@pytest.mark.parametrize("url", ["https://10.0.0.1", "http://", "ftp://x"])
def test_a_wrong_address(url):
    with pytest.raises(BoardError, match="isn't the address of a display"):
        WebBoard(url)


def test_no_answer(controller):
    display = controller()
    board = WebBoard(display.url, timeout=0.2)
    display.close()
    time.sleep(0.2)
    with pytest.raises(BoardError, match="can't be reached"):
        board.status(1)


def nudges(controller):
    return [path for method, path, _ in controller.requests if path.endswith("/nudge")]


def test_a_connection_that_cannot_be_made_is_tried_again(controller, monkeypatch):
    """Nothing was sent yet, so the command still goes out once."""
    made = controller()
    board = WebBoard(made.url)
    connect, failures = (
        http.client.HTTPConnection.connect,
        [TimeoutError("timed out"), ConnectionRefusedError("refused")] * 3,
    )

    def flaky(connection):
        if failures:
            raise failures.pop()
        connect(connection)

    monkeypatch.setattr(http.client.HTTPConnection, "connect", flaky)
    board.move(1, "go 20")
    assert not failures and len(nudges(made)) == 1


def test_a_command_whose_answer_gets_lost_is_not_sent_again(controller, monkeypatch):
    made = controller()
    board = WebBoard(made.url)
    answer = http.client.HTTPConnection.getresponse

    def lost(connection):
        answer(connection)
        raise TimeoutError("timed out")

    monkeypatch.setattr(http.client.HTTPConnection, "getresponse", lost)
    with pytest.raises(BoardError, match="doesn't answer: timed out"):
        board.move(1, "go 20")
    assert len(nudges(made)) == 1


def test_the_password_goes_out_with_commands_only(controller, monkeypatch):
    sent, request = [], http.client.HTTPConnection.request

    def record(connection, method, path, body, headers):
        sent.append((method, "X-Admin-Password" in headers))
        request(connection, method, path, body, headers)

    monkeypatch.setattr(http.client.HTTPConnection, "request", record)
    board = WebBoard(controller(password="secret password").url, "secret password")
    board.move(1, "go 20")
    wait_idle(board, [1])
    assert set(sent) == {("GET", False), ("POST", True)}
