"""The calibrator against the real controller and module firmware, see docs/emulator.md. Skipped without an emulator."""

import os

import pytest

pytestmark = pytest.mark.skipif("SFCAL_EMULATOR" not in os.environ, reason="no emulator, see docs/emulator.md")

from emulated import EmulatedBoard, EmulatedCamera  # noqa: E402

from split_flap_calibrator.check import check  # noqa: E402
from split_flap_calibrator.measure import measure, wait_idle  # noqa: E402
from split_flap_calibrator.offsets import calibrate, undo  # noqa: E402
from split_flap_calibrator.sim import demo_drums  # noqa: E402


@pytest.fixture(scope="module")
def wall():
    host, _, port = os.environ["SFCAL_EMULATOR"].partition(":")
    board = EmulatedBoard(host, int(port), may_save=True)
    return board, EmulatedCamera(board, host, int(port) + 1), sorted(board.numbers)


def shows(board, camera, addresses, flap):
    """What the drums really show after the firmware was asked for a flap."""
    for address in addresses:
        board.move(address, f"f {flap}")
    wait_idle(board, addresses)
    return [camera.shown(address) % 52 for address in addresses]


def test_calibrate_and_undo(wall, tmp_path):
    board, camera, addresses = wall
    before = {a: board.all_settings(a) for a in addresses}
    _, changes, left, file = calibrate(board, camera, addresses, demo_drums(), tmp_path)
    assert changes and all(c.result == "saved" for c in changes)
    assert set(left.values()) <= {"already in the middle"}
    for change in changes:
        now = board.all_settings(change.address)
        assert now == before[change.address] | {"foff": change.new}
    assert shows(board, camera, addresses, 20) == pytest.approx([20] * len(addresses), abs=0.1)

    undo(board, file)
    assert [board.all_settings(a)["foff"] for a in addresses] == [before[a]["foff"] for a in addresses]


def test_every_flap_is_checked_and_a_jammed_motor_is_reported(wall):
    board, camera, addresses = wall
    modules = measure(board, camera, addresses, drums=demo_drums())
    for module in modules:
        assert module.early == pytest.approx(camera.early[module.address], abs=0.06)
    move, moves = board.move, []

    def jam(address, command):
        moves.append(command)
        if len(moves) == 60:
            camera.fault(addresses[1], "motor_jam")
        move(address, command)

    board.move = jam
    try:
        check(board, camera, modules)
    finally:
        board.move = move
        camera.fault(addresses[1], "motor_restore")
    assert [m.checked for m in modules] == [52, 0, 52]
    assert modules[1].problem.startswith("stopped") and "short of" in modules[1].problem
    assert all(m.faults == [] for m in modules)
