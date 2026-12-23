import numpy as np

from drawn import VIEW, drums, photo
from split_flap_calibrator.artwork import make_drums
from split_flap_calibrator.faults import Fault, find_faults, join_faults
from split_flap_calibrator.match import Place

NAMES = drums()[0]
FLAPS = [1, 2, 3, 4, 5, 6]


def faults(arts, drum=NAMES, flaps=FLAPS):
    return find_faults([photo(a, seed=i) for i, a in enumerate(arts)], flaps, Place(drum, 0, VIEW, 1.0, 1.0))


def arts(flaps=FLAPS):
    return [NAMES.flaps[n].prints[38.0].copy() for n in flaps]


def test_good_flaps_have_no_faults():
    assert faults(arts()) == []


def test_one_blank_printed_flap_is_one_fault():
    pictures, middle = arts(), 114
    pictures[2][:middle] = 0  # the top of flap 3 and the bottom of flap 4 are the same piece of plastic
    pictures[3][middle:] = 0
    assert faults(pictures) == [Fault(3, "both", "the printed flap with the top of 3 and the bottom of 4 is blank")]


def test_swapped_flaps_are_named():
    found = faults(arts([1, 3, 2, 4, 5, 6]))
    assert found == [Fault(2, "both", "looks like CHELSEA"), Fault(3, "both", "looks like BRENTFORD")]


def test_a_flap_from_nowhere():
    pictures = arts()
    pictures[4][:] = 0
    pictures[4][:, 300:700] = 255
    assert faults(pictures) == [Fault(5, "both", "doesn't match")]


def test_no_artwork_is_not_checked_unless_it_is_another_flap():
    items = [{"kind": "blank"}] + [{"kind": "text", "text": w} for w in ("LEEDS", "FULHAM", "EVERTON", "CHELSEA")]
    drum = make_drums({"name": [*items, {"kind": "symbol", "symbol": "lion"}]})[0]
    lion = np.zeros_like(drum.flaps[1].prints[38.0])
    lion[60:170, 500:700] = 255
    good = [drum.flaps[n].prints[38.0] for n in (1, 2, 3, 4)]
    assert faults([*good, lion], drum, [1, 2, 3, 4, 5]) == [Fault(5, "both", "not checked")]
    assert faults([*good, good[1]], drum, [1, 2, 3, 4, 5]) == [Fault(5, "both", "looks like FULHAM")]


def test_the_last_flap_carries_the_bottom_of_the_first():
    assert len(join_faults({51: ("blank", None), 0: (None, "blank")}, 52)) == 1
    assert len(join_faults({50: ("blank", None), 0: (None, "blank")}, 52)) == 2
