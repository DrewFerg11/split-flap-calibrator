import json

import pytest

from split_flap_calibrator.analysis import Spot
from split_flap_calibrator.board import BoardError
from split_flap_calibrator.camera import CameraError
from split_flap_calibrator.cli import main
from split_flap_calibrator.match import Place
from split_flap_calibrator.measure import Module
from split_flap_calibrator.offsets import BackupError, Change, back_up, calibrate, plan, read_backup, undo
from split_flap_calibrator.sim import SimBoard, demo_drums

OLD = 8142


def quiet(text):
    pass


def saves(board):
    return [c for c in board.commands if c.startswith("set")]


def test_calibrate_and_undo(tmp_path):
    board = SimBoard(0)  # 7 and 9 are more than a flap off, 3 is in the middle
    early = dict(board.early)
    modules, changes, left, file = calibrate(board, board, [3, 7, 9], demo_drums(), tmp_path, quiet)
    assert [(c.address, c.result) for c in changes] == [(7, "saved"), (9, "saved")]
    assert left == {3: "already in the middle"}
    for address in (7, 9):
        board.move(address, "f 10")
        assert board.shown(address) % 52 == pytest.approx(10, abs=0.1)
        assert board.saved[address] == {"cpr": 10856, "flaps": 52, "lead": 8, "foff": board.saved[address]["foff"]}
        assert board.early[address] == early[address]
    assert board.saved[3]["foff"] == OLD
    assert {m["address"]: m["settings"]["foff"] for m in json.loads(file.read_text())["modules"]} == dict.fromkeys(
        (3, 7, 9), OLD
    )

    board.commands.clear()
    assert [(address, result.split()[0]) for address, _, result in undo(board, file)] == [(7, "offset"), (9, "offset")]
    assert [board.saved[a]["foff"] for a in (3, 7, 9)] == [OLD] * 3
    assert all(c.startswith("set foff") for c in board.commands)  # nothing moves
    assert [result for _, _, result in undo(board, file)] == [f"already at {OLD}"] * 2


@pytest.mark.parametrize("failure", ["dark", "unplugged"])
def test_an_offset_that_is_not_proven_is_put_back(failure, tmp_path):
    board = SimBoard(0)
    picture = board.picture

    def fail():
        if not saves(board):
            return picture()
        if failure == "unplugged":
            raise CameraError("the camera stopped sending pictures")
        return picture() // 50

    board.picture = fail
    said = []
    if failure == "unplugged":
        with pytest.raises(CameraError):
            calibrate(board, board, [9], demo_drums(), tmp_path, said.append)
    else:
        _, changes, _, _ = calibrate(board, board, [9], demo_drums(), tmp_path, said.append)
        assert changes[0].after is None and changes[0].result.startswith("put back")
    assert said[-1] == f"module 9: offset put back to {OLD}"
    assert len(saves(board)) == 4 and board.saved[9]["foff"] == OLD and board.saved[9]["lead"] == 8


def test_nothing_is_saved_without_a_file_of_old_settings(tmp_path):
    board = SimBoard(0)
    (tmp_path / "backup").write_text("a file where the folder should be")
    with pytest.raises(OSError):
        calibrate(board, board, [9], demo_drums(), tmp_path / "backup", quiet)
    assert saves(board) == []


@pytest.mark.parametrize("when", ["while measuring", "after the backup"])
def test_nothing_is_saved_when_the_addresses_changed(when, tmp_path):
    board = SimBoard(0)
    said, asked = [], []

    def uid(address, missing=None):
        asked.append(address)
        return "first" if len(asked) <= (1 if when == "while measuring" else 2) else "other"

    board.uid = uid
    with pytest.raises(BoardError, match="addresses have changed"):
        calibrate(board, board, [9], demo_drums(), tmp_path, said.append)
    assert saves(board) == []
    if when == "while measuring":  # no file either: its settings and the new offset would be from different modules
        assert said == [] and list(tmp_path.iterdir()) == []
    else:
        assert len(said) == 1  # only where the file is: there is nothing to put back


def module(early=0.4, ahead=0, spread=0.0, score=1.0, **options):
    spots = [Spot(10 + early - spread, 209, 10), Spot(24 + early, 209, 10), Spot(38 + early + spread, 209, 10)]
    place = Place(demo_drums()[0], ahead, None, score, 1.0)
    return Module(1, SimBoard().config, **{"spots": spots, "place": place, **options})


@pytest.mark.parametrize(
    ("measured", "why"),
    [
        (module(early=0.02), "already in the middle"),
        (module(spread=0.32), "its places round the drum differ by 0.32 flap"),
        (module(score=0.5), "flaps not recognized"),
        (module(place=None), "flaps not recognized"),
        (module(problem="not found in the picture"), "not found in the picture"),
        (module(spots=[]), "not measured"),
    ],
)
def test_unclear_modules_are_left_alone(measured, why):
    assert plan([measured], {1: "a"}) == ([], {1: why})


def test_the_new_offset_includes_whole_flaps():
    changes, _ = plan([module(early=0.4, ahead=51)], {1: "a"})
    assert changes[0].new == OLD + round(1.4 * 10856 / 52)


def changed(board, folder, *addresses):
    """A file with old settings, and the board as calibrate leaves it."""
    changes = [Change(a, board.uid(a), 0.5, OLD, OLD + 104) for a in addresses]
    file = back_up(board, {a: board.uid(a) for a in addresses}, changes, folder)
    for a in addresses:
        board.saved[a]["foff"] = OLD + 104
    return file


def test_undo_finds_modules_by_hardware_id(tmp_path):
    board = SimBoard()
    file = changed(board, tmp_path, 1, 2)
    uid, now_at = board.uid, {1: 5, 5: 1, 2: 40}  # 1 and 5 have swapped addresses and 2 has been taken out
    board.uid = lambda address, missing=None: uid(now_at.get(address, address))
    board.saved[5], board.saved[1] = board.saved[1], board.saved[5]
    results = undo(board, file)
    assert [(address, result) for address, _, result in results] == [
        (5, f"offset back from {OLD + 104} to {OLD}"),
        (None, "not on the display"),
    ]
    assert board.saved[5]["foff"] == OLD and saves(board) == [f"set foff {OLD}"]


def test_undo_leaves_an_offset_alone_that_was_changed_since(tmp_path):
    board = SimBoard()
    file = changed(board, tmp_path, 1)
    board.saved[1]["foff"] = 9000
    assert undo(board, file)[0][2] == "left alone: its offset was changed to 9000 since"
    assert saves(board) == []


@pytest.mark.parametrize("content", ["", "[]", "{}", '{"schema": 2}', '{"schema": 1, "modules": [{"uid": 1}]}', "\xff"])
def test_a_bad_file_with_old_settings(content, tmp_path, capsys):
    file = tmp_path / "offsets-1.json"
    file.write_text(content, encoding="latin-1")
    with pytest.raises(BackupError):
        read_backup(file)
    with pytest.raises(SystemExit):  # before the port is opened
        main(["undo", "--port", "none", str(file)])
    assert "offsets-1.json" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("foff", "code", "said"), [(OLD + 104, 0, "offset back"), (OLD, 0, "already at"), (9000, 1, "left alone")]
)
def test_undo_says_whether_everything_is_back(foff, code, said, tmp_path, capsys, monkeypatch):
    board = SimBoard()
    changed(board, tmp_path, 1)
    board.saved[1]["foff"] = foff
    monkeypatch.setattr(board, "close", lambda: None, raising=False)
    monkeypatch.setattr("split_flap_calibrator.board.SerialBoard", lambda *args, **options: board)
    assert main(["undo", "--port", "none", "--backup", str(tmp_path)]) == code
    assert said in capsys.readouterr().out


def test_a_save_that_may_have_arrived_is_put_back(tmp_path):
    """The module took the offset, but its answer got lost."""
    board = SimBoard(0)
    save, said = board.save_setting, []

    def lost(address, name, value):
        save(address, name, value)
        if len(saves(board)) == 2:
            raise BoardError("module 9 didn't save foff")

    board.save_setting = lost
    with pytest.raises(BoardError):
        calibrate(board, board, [9], demo_drums(), tmp_path, said.append)
    assert board.saved[9]["foff"] == OLD and said[-1] == f"module 9: offset put back to {OLD}"


@pytest.mark.parametrize("command", ["undo", "calibrate"])
def test_a_port_that_does_not_open_is_one_line(command, tmp_path, capsys, monkeypatch):
    def unplugged(*args, **options):
        raise OSError("could not open port")

    changed(SimBoard(), tmp_path, 1)
    monkeypatch.setattr("split_flap_calibrator.board.SerialBoard", unplugged)
    monkeypatch.setattr("split_flap_calibrator.cli.load_drums", lambda *args: [])
    more = [] if command == "undo" else ["--modules", "1", "--flaps", "list.json"]
    assert main([command, "--port", "none", "--backup", str(tmp_path), *more]) == 1
    assert capsys.readouterr().err == "Stopped: could not open port\n"


def test_undo_without_old_settings(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["undo", "--port", "none", "--backup", str(tmp_path)])
    assert "no old settings" in capsys.readouterr().err
