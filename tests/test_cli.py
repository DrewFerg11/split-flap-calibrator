import re
import signal
from pathlib import Path

import cv2
import numpy as np
import pytest

from split_flap_calibrator import camera
from split_flap_calibrator.cli import main
from split_flap_calibrator.sim import SimBoard, demo_drums

OLD = 8142


class StillCamera:
    def __init__(self, index, exposure=None):
        if index == 7:
            raise camera.CameraError("camera 7 didn't open")
        self.asked = index, exposure

    def picture(self):
        picture = np.zeros((90, 160, 3), np.uint8)
        picture[:9] = 255
        return picture

    def close(self):
        pass


def test_look_saves_one_picture_and_leaves_the_display_alone(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(camera, "Camera", StillCamera)
    monkeypatch.setattr("split_flap_calibrator.cli.open_board", None)
    file = tmp_path / "rüns" / "look.jpg"  # OpenCV can't write to such a folder itself on Windows
    assert main(["look", "--camera", "1", "--exposure", "-6", "--save", str(file)]) == 0
    assert "160 x 90, brightness 26 of 255, 10.0% burnt out" in capsys.readouterr().out
    assert cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), cv2.IMREAD_COLOR).shape == (90, 160, 3)


def test_it_knows_its_version(capsys):
    with pytest.raises(SystemExit) as end:
        main(["--version"])
    assert end.value.code == 0
    assert re.fullmatch(r"sfcal \d+\.\d+.*\n", capsys.readouterr().out)


def test_look_without_a_camera_or_a_folder(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(camera, "Camera", StillCamera)
    assert main(["look", "--camera", "7", "--save", str(tmp_path / "look.jpg")]) == 1
    assert capsys.readouterr().err == "Stopped: camera 7 didn't open\n"
    (tmp_path / "file").write_text("")
    assert main(["look", "--save", str(tmp_path / "file" / "look.jpg")]) == 1
    assert capsys.readouterr().err.startswith("Stopped: ")


def test_ending_the_program_puts_unproven_offsets_back(tmp_path, capsys, monkeypatch):
    board = SimBoard(0)
    offsets = []

    class Camera(StillCamera):
        def picture(self):
            if board.saved[9]["foff"] != OLD:
                offsets.append(board.saved[9]["foff"])
                signal.raise_signal(signal.SIGTERM)
            return board.picture()

    monkeypatch.setattr(camera, "Camera", Camera)
    monkeypatch.setattr("split_flap_calibrator.cli.open_board", lambda port, may_save: board)
    monkeypatch.setattr("split_flap_calibrator.cli.load_drums", lambda *args: demo_drums())
    before = signal.getsignal(signal.SIGTERM)
    try:
        code = main(
            ["calibrate", "--port", "none", "--modules", "9", "--flaps", "list.json", "--backup", str(tmp_path)]
        )
    finally:
        signal.signal(signal.SIGTERM, before)
    printed = capsys.readouterr()
    assert code == 1 and printed.err == "Stopped\n"
    assert offsets and board.saved[9]["foff"] == OLD
    assert f"module 9: offset put back to {OLD}" in printed.out


COMMANDS = re.findall(r"^sfcal (.+)$", (Path(__file__).parents[1] / "docs" / "agents.md").read_text("utf-8"), re.M)


@pytest.mark.parametrize("command", COMMANDS)
def test_the_commands_in_the_agent_guide_exist(command, capsys):
    with pytest.raises(SystemExit) as stopped:
        main([*command.split(), "--help"])
    assert stopped.value.code == 0
    known = capsys.readouterr().out
    assert all(option in known for option in re.findall(r"--\w+", command))
