import json
from pathlib import Path

import numpy as np
import pytest

from controller import Controller
from flap_display import FlapDisplay
from split_flap_calibrator import camera
from split_flap_calibrator.board import BoardError
from split_flap_calibrator.cli import main
from split_flap_calibrator.offsets import BackupError
from split_flap_calibrator.sim import SimBoard
from split_flap_calibrator.split_flap_display.board import DisplayBoard
from split_flap_calibrator.split_flap_display.calibrate import calibrate, read_backup, shows, undo
from split_flap_calibrator.split_flap_display.drum import Unclear, changed, find_blank, find_drops
from split_flap_calibrator.split_flap_display.measure import measure
from split_flap_calibrator.split_flap_display.sim import SimDisplay, print_flap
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
    display = SimDisplay(columns=4, default=False)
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
    assert problems[4].startswith("can't tell which of its flaps is the blank one")
    assert problems[5].startswith("its magnet wasn't where it should be")
    assert problems[6:] == [None, None]


@pytest.mark.parametrize("count", [2, 3, 4])
@pytest.mark.parametrize("times", [1, 2])
def test_something_else_that_moves_is_not_taken_for_a_module(times, count):
    """As on a real display. It is looked for once more, and only given up when that is disturbed too."""
    display, taken = SimDisplay(columns=2), []
    picture = display.picture

    def passing_by():
        image = picture()
        taken.append(1)
        if len(taken) in (4, 2 * count + 2)[:times]:  # the first look at module 2, and the second one after all modules
            image[:, 60:] = 200
        return image

    display.picture = passing_by
    first, second, *others = measure(display, display, list(range(1, count + 1)))
    assert not any(module.problem for module in [first, *others])
    if times == 1:
        assert second.problem is None and away(second, display.drums[2].starts) <= NUDGE / 2 + 0.5
    else:
        assert second.problem.startswith("something else changed in the picture")


@pytest.mark.parametrize("disturbed", ["one turn", "both turns", "one turn, and its magnet is lost"])
def test_a_module_that_was_unclear_gets_a_second_turn(disturbed):
    display, doing = SimDisplay(columns=2), []
    picture, jog, moved = display.picture, display.jog, []

    def flickering():
        """A light on module 2, on and off."""
        image = picture()
        if doing and doing[-1].startswith("Watching the flaps fall" + ":" * (disturbed != "both turns")):
            x, y, width, height = display.window(2)
            image[y : y + height // 2, x : x + width] |= 255 * (len(moved) // 3 % 2)
        return image

    def jogging(steps):
        moved.append(set(steps))
        if "magnet" in disturbed and len(moved) == 50:
            display.drums[2].lost += 1
        jog(steps)

    display.picture, display.jog = flickering, jogging
    first, second, third = measure(display, display, [1, 2, 3], doing.append)
    assert first.problem is None and third.problem is None
    again = any(text.startswith("Watching the flaps fall again:") for text in doing)
    if "magnet" in disturbed:
        assert not again and second.problem.startswith("its magnet wasn't where it should be")
        return
    assert again and moved[-1] == {2}  # the others don't have to turn again
    if disturbed == "one turn":
        assert second.problem is None and away(second, display.drums[2].starts) <= NUDGE / 2 + 0.5
    else:
        assert "did the light change?" in second.problem and second.starts is None


def test_a_missing_drop_is_not_made_up():
    places = np.arange(0, 2048, 9.0)
    changes = np.ones(len(places))
    falls = [int(np.argmin(np.abs(places - (20 + i * 2048 / 37)))) for i in range(37)]
    changes[falls] = 30
    assert list(find_drops(changes, places, 2048, 37)) == list(places[falls])
    changes[falls[12]] = 1.1
    with pytest.raises(Unclear, match="only 36 of its 37"):
        find_drops(changes, places, 2048, 37)


def test_a_letter_that_slid_a_little_is_the_same_letter():
    """I and J are the most alike of all neighbors. On a real display the slide hid that J had fallen."""
    i, j = 200 * print_flap("I"), 200 * print_flap("J")
    slid = np.roll(i, 5, axis=0)
    assert max(changed(i, slid), changed(i, slid + 30)) < changed(i, j) / 4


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
    display.drums[1].saved = {"stepsPerRot": 2048, "flaps": [(100 + 55 * i) % 2048 for i in range(37)]}
    first, second = DisplayBoard(web(display, offset=30).url).modules()
    # The magnet counts as 730 + 30 there, and a flap 100 steps after the magnet without offset as 730 + 100.
    assert first.stops[:2] == (70, 125)
    assert second.stops[:2] == ((0 - 760) % 2048, (55 - 760) % 2048)


def test_firmware_that_found_no_second_row(web):
    stand_in = web(SimDisplay(columns=2))
    stand_in.settings |= {"wireOffsets": "0,0,0,0", "wire1Offsets": ""}
    assert DisplayBoard(stand_in.url).layout() == [(1, 1, 1), (2, 1, 2), (3, 1, 3), (4, 1, 4)]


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


def test_a_run_holds_out_for_a_while_of_bad_wifi(web):
    """A weak connection loses parts of the longest answer first, which is the one with all the stops."""
    stand_in = web()
    board = DisplayBoard(stand_in.url, pace=1000)
    board.home()
    stand_in.cut = 8
    board.jog({1: 5})
    assert board.modules()[0].position == 5 and stand_in.cut == 0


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


def right(display, number):
    """How many letters a module now shows right."""
    drum = display.drums[number]
    return sum(
        int(np.argmin([(stop - start) % drum.turn for start in drum.starts])) == i
        for i, stop in enumerate(drum.stops())
    )


@pytest.mark.parametrize(("flaps", "seed"), [(37, 0), (48, 2)])
def test_calibrating_makes_every_letter_right_and_undo_puts_it_back(flaps, seed, tmp_path):
    display = SimDisplay(seed, flaps, columns=2)
    before = [display.calibration(n) for n in display.drums]
    assert sum(right(display, n) < flaps for n in display.drums) >= 2  # there is something to correct
    _, changes, left, file = calibrate(display, display, list(display.drums), tmp_path)
    assert [c.result for c in changes] == ["saved"] * 4 and not left
    assert [right(display, n) for n in display.drums] == [flaps] * 4
    for number, drum in display.drums.items():
        assert drum.steps == drum.turn or abs(drum.steps - drum.turn) <= 3
        margin = [
            min((stop - drum.starts[i]) % drum.turn, (drum.starts[(i + 1) % flaps] - stop) % drum.turn)
            for i, stop in enumerate(drum.stops())
        ]
        assert min(margin) > 0.25 * drum.flap, number
    assert undo(display, file) == [(n, "old stops back") for n in display.drums]
    assert [display.calibration(n) for n in display.drums] == before
    assert undo(display, file) == [(n, "already has its old stops") for n in display.drums]


def test_what_is_right_already_is_left_alone(tmp_path):
    display = SimDisplay(columns=1)
    calibrate(display, display, [1], tmp_path)
    saved = display.calibration(1)
    _, changes, left, file = calibrate(display, display, [1], tmp_path)
    assert (changes, left, file) == ([], {1: "already in the middle of every flap"}, None)
    assert display.calibration(1) == saved


def test_stops_that_the_pictures_do_not_prove_are_put_back(tmp_path):
    display = SimDisplay(columns=1)
    save = display.save

    def slip(calibrations):  # one drum slips a flap when the other gets new stops too
        save(calibrations)
        if len(calibrations) == 2:
            display.drums[2].starts = [start + display.drums[2].flap for start in display.drums[2].starts]

    display.save = slip
    _, changes, _, _ = calibrate(display, display, [1, 2], tmp_path)
    assert changes[0].result == "saved"
    assert changes[1].result == "put back: not every letter was right" and len(changes[1].wrong) > 30
    assert display.calibration(1) == changes[0].new and display.calibration(2) == changes[1].old


@pytest.mark.parametrize("error", [KeyboardInterrupt, camera.CameraError])
def test_a_run_that_breaks_off_puts_everything_back(error, tmp_path):
    display = SimDisplay(columns=1)
    before, picture = display.calibration(1), display.picture

    def fail():
        if display.calibration(1) != before:
            raise error
        return picture()

    display.picture = fail
    with pytest.raises(error):
        calibrate(display, display, [1], tmp_path)
    assert display.calibration(1) == before


def test_undo_leaves_alone_what_was_changed_since(tmp_path):
    display = SimDisplay(columns=1)
    _, _, _, file = calibrate(display, display, [1, 2], tmp_path)
    other = display.calibration(1) | {"stepsPerRot": 2044}
    display.save({1: other})
    assert undo(display, file) == [(1, "left alone: its stops were changed since"), (2, "old stops back")]
    assert display.calibration(1) == other


@pytest.mark.parametrize("text", ["", "[]", '{"schema": 1, "modules": []}', '{"schema": 1, "display": "other"}'])
def test_other_files_are_not_taken_for_old_stops(text, tmp_path):
    (tmp_path / "stops.json").write_text(text)
    with pytest.raises(BackupError):
        read_backup(tmp_path / "stops.json")


def test_a_letter_is_told_from_its_neighbors_only():
    rng = np.random.default_rng(0)
    photos = [rng.uniform(0, 255, (20, 20)).astype(np.float32) for _ in range(37)]
    photos[27] = photos[15]  # 0 looks like O
    seen = photos[15] + rng.normal(0, 3, (20, 20)).astype(np.float32)
    assert shows(seen, 15, photos) and shows(seen, 27, photos)
    assert not shows(seen, 14, photos) and not shows(seen, 16, photos)
    assert not shows(seen, 5, photos)


def test_saving_over_the_network(web, tmp_path):
    stand_in = web(offset=-12)
    reader = DisplayBoard(stand_in.url, pace=1000)
    with pytest.raises(ValueError, match="refused"):
        reader.save({1: {"stepsPerRot": 2048, "flaps": []}})
    board = DisplayBoard(stand_in.url, may_save=True, pace=1000)
    _, changes, _, file = calibrate(board, stand_in.display, [2], tmp_path)
    module, drum = board.modules()[1], stand_in.display.drums[2]
    assert changes[0].result == "saved"
    after = drum.starts[1:] + drum.starts[:1]
    middles = [a + ((b - a) % drum.turn) / 2 for a, b in zip(drum.starts, after, strict=True)]
    assert max(abs((a - b + 1024) % 2048 - 1024) for a, b in zip(module.stops, middles, strict=True)) < NUDGE
    assert board.modules()[0].stops == reader.modules()[0].stops  # the other module kept its own
    assert undo(board, file) == [(2, "old stops back")]
    assert board.modules()[1].stops == reader.modules()[1].stops


def test_saving_waits_for_a_move_that_is_still_going_on(web):
    stand_in = web()
    board = DisplayBoard(stand_in.url, may_save=True, pace=1000)
    route, busy = stand_in.route, [1, 1, 1]

    def answer(method, path, body):
        return (
            (409, {"type": "error", "message": "Busy"})
            if method == "POST" and busy.pop()
            else route(method, path, body)
        )

    busy.insert(0, 0)
    stand_in.route = answer
    board.save({1: {"stepsPerRot": 2040, "flaps": []}})
    assert board.calibration(1)["stepsPerRot"] == 2040 and not busy


@pytest.mark.parametrize("command", ["measure", "check", "calibrate"])
def test_sfcal_with_a_simulated_one(command, capsys):
    assert main(["sim", "--display", "Split-Flap-Display", "--run", command]) == 0
    printed = capsys.readouterr().out
    assert ("No settings were saved" in printed) == (command != "calibrate")
    if command == "calibrate":
        assert "     1            37  saved" in printed
    else:
        assert "2          0      -0.15 flap" in printed


def test_sfcal_with_a_display_at_an_address(web, monkeypatch, capsys, tmp_path):
    stand_in = web()

    class Camera:
        def __init__(self, index, exposure=None):
            self.picture = stand_in.display.picture

        def close(self):
            pass

    monkeypatch.setattr(camera, "Camera", Camera)
    monkeypatch.setattr("split_flap_calibrator.split_flap_display.board.time.sleep", lambda seconds: None)
    at, folder = ["--port", stand_in.url], ["--backup", str(tmp_path)]
    assert main(["measure", *at, "--modules", "1-2"]) == 0
    assert "stops early by" in capsys.readouterr().out
    assert main(["measure", *at, "--modules", "1-3"]) == 1
    assert "there is no module 3: this display has 2" in capsys.readouterr().err
    assert main(["calibrate", *at, *folder, "--modules", "1-2"]) == 0
    assert len(stand_in.display.calibration(1)["flaps"]) == 37
    assert main(["undo", *at, *folder]) == 0
    assert "module 1: old stops back" in capsys.readouterr().out
    assert stand_in.display.calibration(1)["flaps"] == []


@pytest.mark.parametrize("command", ["measure", "calibrate"])
def test_a_flap_list_is_refused_before_anything_moves(web, command, capsys):
    stand_in = web()
    with pytest.raises(SystemExit):
        main([command, "--port", stand_in.url, "--modules", "1-2", "--flaps", "flap-sets.json"])
    assert "needs no --flaps" in capsys.readouterr().err
    assert not [r for r in stand_in.requests if r[0] == "POST"]
