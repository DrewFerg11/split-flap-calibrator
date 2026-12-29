import json
from pathlib import Path

import numpy as np
import pytest

from controller import Controller
from flap_display import FlapDisplay
from split_flap_calibrator import camera
from split_flap_calibrator.board import BoardError
from split_flap_calibrator.cli import main
from split_flap_calibrator.sim import SimBoard
from split_flap_calibrator.split_flap_display.board import DisplayBoard
from split_flap_calibrator.split_flap_display.drum import Unclear, find_blank, find_drops
from split_flap_calibrator.split_flap_display.measure import measure
from split_flap_calibrator.split_flap_display.sim import SimDisplay
from split_flap_calibrator.web import is_split_flap_display

REAL = json.loads((Path(__file__).parent / "data" / "split-flap-display-2026-12-22.json").read_text("utf-8"))["starts"]
NUDGE = 9  # steps: a drop is placed half way in one


@pytest.fixture
def web():
    """Starts stand-ins for a display's web API."""
    started = []

    def start(display=None, **options):
        started.append(FlapDisplay(display or SimDisplay(columns=1), **options))
        return started[-1]

    yield start
    for one in started:
        one.close()


def away(module, starts):
    """Steps between where the letters start to show and where they were found to, at most."""
    turn = module.turn
    return np.abs((module.starts - np.array(starts) + turn / 2) % turn - turn / 2).max()


@pytest.mark.parametrize(("flaps", "seed"), [(37, 0), (37, 1), (48, 0), (48, 1)])
def test_every_flap_of_a_drum_is_found(flaps, seed):
    display = SimDisplay(seed, flaps, columns=2)
    modules = measure(display, display, list(display.drums))
    assert [m.problem for m in modules] == [None] * 4
    for module in modules:
        drum = display.drums[module.number]
        assert module.turn == drum.turn
        assert away(module, drum.starts) <= NUDGE / 2 + 0.5
        for i, stop in enumerate(drum.stops()):
            since = [(stop - start) % drum.turn for start in drum.starts]
            if min(min(since), drum.turn - max(since)) > NUDGE:  # closer to a falling flap it could be either
                assert (int(np.argmin(since)) != i) == (i in module.wrong)


def test_drums_spaced_as_on_a_real_display():
    display = SimDisplay(columns=8)
    for drum, starts in zip(display.drums.values(), REAL, strict=False):
        drum.turn, drum.starts = 2048, starts
    modules = measure(display, display, list(range(1, 16)))
    for module, starts in zip(modules, REAL, strict=True):
        assert module.problem is None
        assert away(module, starts) <= NUDGE / 2 + 0.5


def test_modules_without_a_clear_answer_get_a_problem_and_the_others_a_result():
    display = SimDisplay(columns=4)
    drums = display.drums
    drums[1].enabled = False
    drums[2].jog = lambda steps: None  # its gear is broken
    drums[3].starts[21] = drums[3].starts[22]  # two flaps fall together
    drums[4].last_turn = drums[4].turn = 1900  # it slips

    def shows(number):
        flap, part = drums[number].shows()
        return (0 if number == 5 and flap == 9 else flap), part  # the print has come off one flap

    display.shows = shows
    home = drums[6].home

    def lose():
        home()
        drums[6].lost += 1

    drums[6].home = lose
    problems = [m.problem for m in measure(display, display, list(range(1, 9)))]
    assert problems[0] == "switched off in the display"
    assert problems[1] == "not found in the picture"
    assert "fall clearly" in problems[2] or "fell together" in problems[2]
    assert problems[3] == "a turn took 1900 steps instead of about 2048"
    assert problems[4] == "can't tell which of its flaps is the blank one"
    assert problems[5].startswith("its magnet wasn't where it should be")
    assert problems[6:] == [None, None]


def test_a_missing_drop_is_not_made_up():
    places = np.arange(0, 2048, 9.0)
    changes = np.ones(len(places))
    falls = [int(np.argmin(np.abs(places - (20 + i * 2048 / 37)))) for i in range(37)]
    changes[falls] = 30
    assert list(find_drops(changes, places, 2048, 37)) == list(places[falls])
    changes[falls[12]] = 1.1
    with pytest.raises(Unclear, match="only 36 of its 37"):
        find_drops(changes, places, 2048, 37)


def test_the_blank_flap_must_stand_out():
    assert find_blank([30, 28, 7, 40]) == 2
    with pytest.raises(Unclear):
        find_blank([30, 28, 20, 40])


def test_the_display_is_measured_over_the_network(web):
    stand_in = web(offset=-12)
    board = DisplayBoard(stand_in.url, pace=1000)
    assert board.layout() == [(1, 1, 1), (2, 2, 1)]
    modules = measure(board, stand_in.display, [1, 2])
    for module in modules:
        assert away(module, stand_in.display.drums[module.number].starts) <= NUDGE / 2 + 0.5
    assert {(method, path) for method, path, _ in stand_in.requests} == {
        ("GET", "/settings"),
        ("GET", "/calibration"),
        ("POST", "/calibration/move"),
    }
    assert "a secret" not in repr(vars(board))


def test_stops_include_the_offset_of_a_module(web):
    display = SimDisplay(columns=1)
    display.drums[1].saved = [(100 + 55 * i) % 2048 for i in range(37)]
    first, second = DisplayBoard(web(display, offset=30).url).modules()
    # The magnet counts as 730 + 30 there, and a flap 100 steps after the magnet without offset as 730 + 100.
    assert first.stops[:2] == (70, 125)
    assert second.stops[:2] == ((0 - 760) % 2048, (55 - 760) % 2048)


def test_settings_that_need_a_restart_first(web):
    stand_in = web()
    stand_in.settings["magnetPosition"] += 5
    with pytest.raises(BoardError, match="restart the display"):
        DisplayBoard(stand_in.url)


def test_a_display_that_moves_by_itself_is_noticed(web):
    stand_in = web()
    board = DisplayBoard(stand_in.url, pace=1000)
    board.jog({1: 5})
    stand_in.extra += 1  # a clock went on
    with pytest.raises(BoardError, match="moved by itself"):
        board.jog({1: 5})


def test_a_lost_answer_does_not_move_twice(web):
    stand_in = web()
    board = DisplayBoard(stand_in.url, pace=1000)
    board.home()
    stand_in.lose = 1
    board.jog({1: 5})
    assert board.modules()[0].position == 5
    assert [body["action"] for method, _, body in stand_in.requests if method == "POST"] == ["home", "jog"]


def test_a_restart_is_noticed(web):
    stand_in = web()
    board = DisplayBoard(stand_in.url, pace=1000)
    board.home()
    stand_in.completed = -1
    with pytest.raises(BoardError, match="restarted"):
        board.home()


def test_which_kind_of_display_it_is(web):
    display, controller = web(), Controller(SimBoard())
    try:
        assert is_split_flap_display(display.url)
        assert not is_split_flap_display(controller.url)
    finally:
        controller.close()
    route = display.route
    display.route = lambda method, path, body: (404, None) if path == "/calibration" else route(method, path, body)
    with pytest.raises(BoardError, match="firmware v1.4.2, which can't be calibrated yet"):
        is_split_flap_display(display.url)
    display.route = lambda method, path, body: (503, {"type": "error", "message": "Display not ready"})
    with pytest.raises(BoardError, match="still starting"):
        is_split_flap_display(display.url)


def test_sfcal_measures_a_simulated_one(capsys):
    assert main(["sim", "--display", "Split-Flap-Display"]) == 0
    printed = capsys.readouterr().out
    assert "No settings were saved" in printed
    assert "2          0      -0.15 flap" in printed


def test_sfcal_measures_a_display_at_an_address(web, monkeypatch, capsys):
    stand_in = web()

    class Camera:
        def __init__(self, index, exposure=None):
            self.picture = stand_in.display.picture

        def close(self):
            pass

    monkeypatch.setattr(camera, "Camera", Camera)
    monkeypatch.setattr("split_flap_calibrator.split_flap_display.board.time.sleep", lambda seconds: None)
    assert main(["measure", "--port", stand_in.url, "--modules", "1-2"]) == 0
    assert "stops early by" in capsys.readouterr().out
    assert main(["measure", "--port", stand_in.url, "--modules", "1-3"]) == 1
    assert "there is no module 3: this display has 2" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["check", "calibrate"])
def test_what_does_not_work_yet_is_refused_before_anything_moves(web, command, capsys):
    stand_in = web()
    with pytest.raises(SystemExit):
        main([command, "--port", stand_in.url, "--modules", "1-2"])
    assert f"{command} can't be used with a Split-Flap-Display yet" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["measure", "--port", stand_in.url, "--modules", "1-2", "--flaps", "flap-sets.json"])
    assert "needs no --flaps" in capsys.readouterr().err
    assert not [r for r in stand_in.requests if r[0] == "POST"]
