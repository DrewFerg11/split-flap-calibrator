from dataclasses import replace

import numpy as np
import pytest

from split_flap_calibrator.analysis import Spot
from split_flap_calibrator.artwork import make_drums
from split_flap_calibrator.check import check
from split_flap_calibrator.cli import report, report_faults, run
from split_flap_calibrator.faults import Fault
from split_flap_calibrator.match import Place, View
from split_flap_calibrator.measure import Module, inside, recognize
from split_flap_calibrator.sim import SCALE, SimBoard, demo_drums

ADDRESS = 2


def seen_at(box):
    x, y, width, height = inside(box)
    return View(SCALE, x + width / 2, y + height / 2)


def measured(early=1.4, expected=None, address=ADDRESS):
    """A board with one module that has been measured."""
    board = SimBoard(0)
    board.early[address] = early
    board.move(address, "home")
    whole = round(early)
    module = Module(
        address,
        board.config,
        box=board.window(address),
        spots=[Spot(10 + early - whole, 209, 10)],
        place=Place(expected or board.drum(address), -whole % 52, seen_at(board.window(address)), 1.0, 1.0),
    )
    assert module.early == pytest.approx(early)
    return board, module


def printed(board, changes):
    """Fit other flaps than the list says. changes: {flap: the flap whose print it really has}."""
    drum = board.drum(ADDRESS)
    flaps = list(drum.flaps)
    for flap, really in changes.items():
        flaps[flap] = drum.flaps[really]
    fitted = replace(drum, flaps=tuple(flaps))
    board.drum = lambda address: fitted


@pytest.mark.parametrize("early", [0.0, 1.4, -0.49])
def test_a_good_module_has_all_its_flaps_checked(early):
    board, module = measured(early)
    check(board, board, [module])
    assert (module.checked, module.faults, module.problem) == (52, [], None)
    turned = sum(int(c.split()[1]) for c in board.commands if c.startswith("go"))
    assert turned < 1.1 * board.config.cpr  # nothing to look at twice
    assert all(c.startswith("go ") for c in board.commands[1:])


def test_faulty_flaps_are_found_anywhere_on_the_drum():
    board, module = measured()
    printed(board, {7: 8, 8: 7, 30: 0, 51: 20})
    check(board, board, [module])
    assert module.faults == [
        Fault(7, "both", "looks like 7"),
        Fault(8, "both", "looks like 6"),
        Fault(30, "both", "blank"),
        Fault(51, "both", "looks like 19"),
    ]


def test_wrong_flaps_are_in_the_output_and_not_in_the_exit_code(capsys):
    board = SimBoard(0)
    printed(board, {30: 0})
    assert run("check", board, board, [ADDRESS], demo_drums(), None) == 0
    assert "module 2, flap 30 (29): blank" in capsys.readouterr().out


def test_a_fault_seen_only_once_is_not_reported():
    board, module = measured()
    picture, taken = board.picture, []

    def shadow():
        image = picture()
        taken.append(1)
        if len(taken) == 20:
            image[:] = 25
        return image

    board.picture = shadow
    check(board, board, [module])
    assert len(taken) == 53 and module.checked == 52 and module.faults == []


def test_a_drum_that_slips_is_one_problem_not_dozens():
    board, module = measured()
    move = board.move

    def slip(address, command):
        move(address, command)
        if len(board.commands) == 25:
            board.early[address] += 1

    board.move = slip
    check(board, board, [module])
    assert module.problem == "the drum slipped 1 flap during the turn" and module.faults == []


def test_a_module_that_stops_short_is_reported_and_left_alone():
    board, module = measured()
    other = replace(module, address=5, box=board.window(5))
    board.early[5] = board.early[ADDRESS]
    board.move(5, "home")
    other.place = replace(module.place, view=seen_at(other.box))
    move, sent = board.move, []

    def jam(address, command):
        if address == ADDRESS:
            sent.append(command)
            if len(sent) > 10:
                return
        move(address, command)

    board.move = jam
    check(board, board, [module, other])
    assert module.problem.startswith("stopped 1.0 flaps short of flap") and len(sent) == 11
    assert other.problem is None and other.checked == 52 and other.faults == []


@pytest.mark.parametrize("why", ["no match", "unclear match", "no drum with that many flaps"])
def test_a_module_that_was_not_recognized_is_not_moved(why):
    board, module = measured()
    if why == "unclear match":
        module.place = replace(module.place, score=0.5)
    else:
        module.place = None
    if why == "no drum with that many flaps":
        module.settings = replace(module.settings, flaps=45)
        x, y, width, height = module.box
        module.photos = [(10.4, np.zeros((3 * height, 6 * height + width, 3), np.uint8))]
        recognize(module, [board.drum(ADDRESS)])
        assert module.place is None
    assert module.offset is not None and module.early is None
    board.commands.clear()
    check(board, board, [module])
    assert board.commands == [] and module.checked == 0


@pytest.mark.parametrize(("moves", "flap"), [(10, 10), (52, 7), (53, 30)])
def test_the_report_says_where_a_module_got_stuck(capsys, moves, flap):
    """Also during the second looks: it isn't sent any further, and none of its flaps count as checked."""
    board, module = measured()
    printed(board, {7: 8, 30: 31})
    move, sent = board.move, []

    def jam(address, command):
        sent.append(command)
        if len(sent) <= moves:
            move(address, command)

    board.move = jam
    check(board, board, [module])
    report([module], flaps_known=True)
    row = capsys.readouterr().out.splitlines()[1]
    assert row.split()[0] == "2" and "stopped" in row and row.endswith(f"short of flap {flap}")
    assert len(sent) == moves + 1 and module.checked == 0


def test_flaps_without_artwork_are_listed_on_one_line(capsys):
    items = [{"kind": "blank"}] + [{"kind": "text", "text": str(n)} for n in range(51)]
    items[40:43] = [{"kind": "symbol", "symbol": name} for name in ("lion", "ball", "star")]
    board, module = measured(expected=make_drums({"digit": items})[0])
    drum = board.drum(ADDRESS)
    icon = np.zeros_like(drum.flaps[0].prints[38.0])
    icon[60:170, 60:140] = 255
    flaps = [replace(flap, prints={38.0: icon}) if n in (40, 41, 42) else flap for n, flap in enumerate(drum.flaps)]
    fitted = replace(drum, flaps=tuple(flaps))
    board.drum = lambda address: fitted
    check(board, board, [module])
    report_faults(module)
    assert capsys.readouterr().out == "module 2: no artwork to check these flaps against: 40, 41, 42\n"
    assert sum(c.startswith("go") for c in board.commands) == 52  # a second look wouldn't help
