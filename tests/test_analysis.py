import json
from pathlib import Path

import numpy as np
import pytest

from split_flap_calibrator.analysis import Spot, combine, find_drops, find_spot, locate, new_foff, steady_pictures

PER_FLAP = 10856 / 52
# Nine real modules measured with a webcam: brightness change after each nudge, and encoder counts from the start.
BENCH = json.loads((Path(__file__).parent / "data" / "bench-2026-12-22.json").read_text())


def spot(record):
    def flap_at(count):
        return record["reads"] + (count - record["middle"]) / PER_FLAP

    return find_spot(record["changes"], record["counts"], flap_at, PER_FLAP)


@pytest.mark.parametrize("record", BENCH, ids=lambda r: f"{r['when']}-{r['flap']}-module{r['module']}")
def test_real_recordings_give_one_clean_pair_of_drops(record):
    found = spot(record)
    assert found is not None
    assert found.reads == pytest.approx(record["reads"])
    assert found.window == pytest.approx(record["window"])
    assert len(find_drops(record["changes"], record["counts"])) in (2, 3)


def offsets(when):
    flaps = (10, 24, 38)
    first = {(r["module"], r["flap"]): r for r in reversed(BENCH) if r["when"] == when}
    return {m: combine([spot(first[m, f]) for f in flaps]).early for m in range(1, 10)}


def test_real_board_before_and_after_calibration():
    before, after = offsets("before"), offsets("after")
    # Module 3 stopped 0.58 flap early, which reads the same as 0.42 late until the flap itself is recognized.
    assert before[3] == pytest.approx(-0.42, abs=0.03)
    assert before[1] == pytest.approx(0.44, abs=0.04)
    assert max(abs(early) for early in after.values()) < 0.06


def test_a_small_drop_between_two_similar_flaps_counts():
    # Real drops: the third one changed the picture by 25, less than half as much as the first (59).
    record = next(r for r in BENCH if (r["when"], r["flap"], r["module"]) == ("before", 24, 4))
    drops = [count for count, _ in find_drops(record["changes"], record["counts"])]
    assert np.diff(drops) / PER_FLAP == pytest.approx([1, 1], abs=0.05)


def test_steady_pictures_are_half_way_between_drops():
    middle = Spot(24.3, PER_FLAP, 10, 1000.0)
    counts = list(range(780, 1160, 20))  # from the middle of the flap before to short of the one after
    assert steady_pictures(middle, counts, PER_FLAP) == [(1, pytest.approx(23.3)), (11, pytest.approx(24.3))]


def test_combine_averages_across_the_half_flap_seam():
    result = combine([Spot(10.45, 209, 10), Spot(23.55, 209, 10)])
    assert abs(result.early) == pytest.approx(0.5)
    assert result.spread == pytest.approx(0.05)


@pytest.mark.parametrize(
    ("reads", "shown", "expected"),
    [(10.0, 10, 8142), (24.6, 24, 8267), (51.9, 0, 8121), (11.0, 10, 8351), (0.2, 51, 8393)],
)
def test_new_foff_takes_the_short_way_round(reads, shown, expected):
    assert new_foff(8142, reads, shown, PER_FLAP, 52) == expected


def test_no_drops_and_one_drop_give_nothing():
    counts = list(range(0, 620, 20))
    steady = [4.0 + 0.1 * (i % 3) for i in range(30)]
    assert find_spot(steady, counts, float, PER_FLAP) is None
    steady[12] = 60.0
    assert find_spot(steady, counts, float, PER_FLAP) is None


def test_locate_finds_the_part_that_moved():
    before = np.zeros((300, 400, 3), np.uint8)
    after = before.copy()
    after[100:180, 200:260] = 255
    x, y, width, height = locate(before, after)
    assert (x, y) == (pytest.approx(200, abs=3), pytest.approx(100, abs=3))
    assert (width, height) == (pytest.approx(60, abs=6), pytest.approx(80, abs=6))
    assert locate(before, before) is None
