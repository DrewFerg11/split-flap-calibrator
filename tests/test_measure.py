import pytest

from split_flap_calibrator.cli import main
from split_flap_calibrator.measure import measure
from split_flap_calibrator.sim import SimBoard


@pytest.mark.parametrize("seed", range(3))
def test_simulated_board(seed):
    board = SimBoard(seed)
    modules = measure(board, board, list(board.early))
    assert [m.problem for m in modules] == [None] * 9
    for module in modules:
        assert module.offset.early == pytest.approx(board.early[module.address], abs=0.06)
        x, y = 40 + (module.address - 1) % 3 * 320, 30 + (module.address - 1) // 3 * 290
        assert x <= module.box[0] and module.box[0] + module.box[2] <= x + 210
        assert y <= module.box[1] and module.box[1] + module.box[3] <= y + 250


def test_a_module_that_does_not_show_is_reported_and_left_out():
    board = SimBoard(1)
    picture = board.picture

    def covered():
        image = picture()
        image[30:280, 40:250] = 0  # something stands in front of module 1
        return image

    board.picture = covered
    first, second = measure(board, board, [1, 2])
    assert first.problem == "not found in the picture" and first.offset is None
    assert second.problem is None


def test_command_line(capsys):
    assert main(["sim"]) == 0
    assert "No settings were saved" in capsys.readouterr().out
