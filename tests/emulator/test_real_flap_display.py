"""Against the real Split-Flap-Display firmware, see docs/emulator.md. Skipped unless SFCAL_FLAP_DISPLAY is set."""

import os
import time

import numpy as np
import pytest

from split_flap_calibrator.board import BoardError
from split_flap_calibrator.split_flap_display.board import DisplayBoard
from split_flap_calibrator.split_flap_display.calibrate import calibrate, undo
from split_flap_calibrator.split_flap_display.measure import measure
from split_flap_calibrator.web import is_split_flap_display

WHERE = os.environ.get("SFCAL_FLAP_DISPLAY")  # "ready HOST KEY", as serve_flap_display.py prints it
if not WHERE:
    pytest.skip("no emulator: set SFCAL_FLAP_DISPLAY", allow_module_level=True)

URL, PACE = "http://127.0.0.1:5701", float(os.environ.get("SFCAL_PACE", 5))


@pytest.fixture(scope="module")
def camera():
    from emulated_flap_display import EmulatedCamera

    _, host, key = WHERE.split()
    return EmulatedCamera(5702, host, key)


@pytest.fixture
def board():
    end = time.monotonic() + 60
    while True:
        try:
            assert is_split_flap_display(URL)
            break
        except BoardError as error:  # it homes every module first
            assert "still starting" in str(error) and time.monotonic() < end, error
            time.sleep(0.5)
    moves, since = None, time.monotonic()  # then it shows a word, which takes longer on a slow computer
    while time.monotonic() - since < max(2, 10 / PACE):
        assert time.monotonic() < end, "the display never came to rest"
        time.sleep(0.1)
        board = DisplayBoard(URL, may_save=True, pace=PACE)
        if board.last["busy"] or board.last["moves"] != moves:
            moves, since = board.last["moves"], time.monotonic()
    return board


def test_every_flap_is_found(board, camera):
    assert board.layout()[8] == (9, 2, 1)
    modules = measure(board, camera, [1, 2, 9, 16])
    for module in modules:
        assert module.problem is None
        real = camera.look()[module.number]["mechanics"]
        assert abs(module.turn - real["steps_per_rotation"]) <= 3
        off = (module.starts - np.array(camera.starts(module.number)) + module.turn / 2) % module.turn - module.turn / 2
        assert np.abs(off).max() <= 8  # half a nudge, and how finely the firmware sees its magnet. A flap is 55


def test_calibrating_and_undoing(board, camera, tmp_path):
    before = [board.calibration(n) for n in (2, 9)]
    _, changes, left, file = calibrate(board, camera, [2, 9], tmp_path)
    assert {c.number: c.result for c in changes} | left == {2: "saved", 9: left.get(9, "saved")}
    assert left.get(9) in (None, "already in the middle of every flap")
    for change in changes:  # as the firmware has them, against where the flaps really are
        real = camera.look()[change.number]["mechanics"]
        turn, starts = real["steps_per_rotation"], np.array(camera.starts(change.number))
        middle = starts + turn / len(starts) / 2
        stops = np.array(board.modules()[change.number - 1].stops)
        assert np.abs((stops - middle + turn / 2) % turn - turn / 2).max() <= 10  # a flap is 55
    assert all(result == "old stops back" for _, result in undo(board, file))
    assert [board.calibration(n) for n in (2, 9)] == before
