import json
from dataclasses import replace

import pytest

from split_flap_calibrator import camera
from split_flap_calibrator.analysis import Spot
from split_flap_calibrator.cli import main
from split_flap_calibrator.match import Place
from split_flap_calibrator.measure import Module, measure
from split_flap_calibrator.sim import SimBoard, demo_drums


@pytest.mark.parametrize("seed", range(3))
def test_simulated_board(seed):
    board = SimBoard(seed)
    modules = measure(board, board, list(board.early))
    assert [m.problem for m in modules] == [None] * 9
    for module in modules:
        early = board.early[module.address]
        assert (module.offset.early - early + 0.5) % 1 - 0.5 == pytest.approx(0, abs=0.06)  # part of a flap only
        assert module.early is None
        x, y, width, height = board.window(module.address)
        assert x - 5 <= module.box[0] and module.box[0] + module.box[2] <= x + width + 5
        assert y - 5 <= module.box[1] and module.box[1] + module.box[3] <= y + height + 5


def test_a_flap_list_gives_whole_flaps_too():
    board = SimBoard(0)
    modules = measure(board, board, [2, 7, 9], drums=demo_drums())
    for module in modules:
        assert module.early == pytest.approx(board.early[module.address], abs=0.06)
        assert module.faults == []
    assert board.early[7] < -1 and board.early[9] > 1  # it did have to find whole flaps


def test_a_blank_flap_is_found_while_measuring():
    board = SimBoard(0, whole=0)
    drum = board.drum(2)
    flaps = list(drum.flaps)
    flaps[24] = flaps[0]
    printed = replace(drum, flaps=tuple(flaps))
    board.drum = lambda address: printed
    module = measure(board, board, [2], drums=demo_drums())[0]
    assert module.early == pytest.approx(board.early[2], abs=0.06)
    assert [(f.flap, f.half, f.problem) for f in module.faults] == [(24, "both", "blank")]


def test_the_wrong_flap_list_gives_no_offset():
    board = SimBoard(1)
    module = measure(board, board, [2], drums=[demo_drums()[0]])[0]
    assert module.offset is not None and module.early is None


def test_a_module_that_does_not_show_is_reported_and_left_out():
    board = SimBoard(1)
    picture = board.picture
    x, y, width, height = board.window(1)

    def covered():
        image = picture()
        image[y : y + height, x : x + width] = 0  # something stands in front of module 1
        return image

    board.picture = covered
    first, second = measure(board, board, [1, 2])
    assert first.problem == "not found in the picture" and first.offset is None
    assert second.problem is None


@pytest.mark.parametrize(("ahead", "early"), [(0, 0), (1, -1), (51, 1), (25, -25), (26, 26), (27, 25)])
def test_whole_flaps_take_the_short_way_round(ahead, early):
    board = SimBoard()
    place = Place(demo_drums()[0], ahead, None, 1.0, 1.0)
    module = Module(1, board.config, spots=[Spot(10.0, 209, 10)], place=place)
    assert module.early == pytest.approx(early)  # just half a drum away counts as early


def test_command_line(capsys):
    assert main(["sim"]) == 0
    printed = capsys.readouterr().out
    assert printed.count("flaps recognized") == 9 and "No settings were saved" in printed


def test_a_full_check_needs_a_flap_list(capsys):
    with pytest.raises(SystemExit):
        main(["check", "--port", "none", "--modules", "1"])
    assert "check needs --flaps" in capsys.readouterr().err


def test_a_camera_that_does_not_open_is_one_line_and_not_a_traceback(monkeypatch, capsys):
    class Board(SimBoard):
        def __init__(self, port, may_save):
            super().__init__()

        def close(self):
            print("closed")

    def broken(*args, **options):
        raise camera.CameraError("camera 0 didn't open")

    monkeypatch.setattr("split_flap_calibrator.board.SerialBoard", Board)
    monkeypatch.setattr(camera, "Camera", broken)
    assert main(["measure", "--port", "none", "--modules", "1"]) == 1
    printed = capsys.readouterr()
    assert printed.err == "Stopped: camera 0 didn't open\n" and printed.out == "closed\n"


BAD_LISTS = ["not json", "{}", "[]", "5", "null"] + [
    json.dumps({"drums": drums})
    for drums in ("digit", {}, {"digit": []}, {"clock": []}, {"digit": 5}, {"digit": ["ALFA"]}, {"digit": [{}]})
]


@pytest.mark.parametrize("content", BAD_LISTS)
def test_a_bad_flap_list_stops_before_anything_moves(content, tmp_path, capsys):
    (tmp_path / "list.json").write_text(content)
    with pytest.raises(SystemExit):
        main(["measure", "--port", "none", "--modules", "1", "--flaps", str(tmp_path / "list.json")])
    assert "can't use the flap list" in capsys.readouterr().err


def test_an_empty_file_name_is_not_the_same_as_no_flap_list(capsys):
    with pytest.raises(SystemExit):
        main(["measure", "--port", "none", "--modules", "1", "--flaps", ""])
    assert "can't use the flap list" in capsys.readouterr().err
