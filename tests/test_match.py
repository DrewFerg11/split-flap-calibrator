import pytest

from drawn import VIEW, drums, photo, photos
from split_flap_calibrator.artwork import make_drums
from split_flap_calibrator.match import find_place, fitting, guess_view

NAMES, NUMBERS = drums()
ASKED = [3, 4, 5, 8, 9, 10]
# A box like the one the camera finds: about one letter high, and not quite in the middle.
ROUGH = guess_view((230, 42, 210, 104))


@pytest.mark.parametrize("drum", [NAMES, NUMBERS], ids=["words", "numbers"])
@pytest.mark.parametrize("ahead", [0, 1, 12])
def test_finds_the_flap_and_where_it_is(drum, ahead):
    place = find_place(photos(drum, [(n + ahead) % 13 for n in ASKED]), ASKED, [drum], ROUGH)
    assert place.clear and place.ahead == ahead
    assert place.view.scale == pytest.approx(VIEW.scale, rel=0.02)
    assert (place.view.x, place.view.y) == (pytest.approx(VIEW.x, abs=3), pytest.approx(VIEW.y, abs=3))


def test_tells_drums_apart():
    other = make_drums({"header_name": [{"kind": "blank"}] + [{"kind": "text", "text": f"CUP {n}"} for n in range(12)]})
    place = find_place(photos(NAMES, ASKED), ASKED, [*other, NAMES], ROUGH)
    assert place.clear and place.drum is NAMES


def test_changing_daylight():
    lit = [photo(NUMBERS.flaps[n].prints[38.0], daylight=20 * (n % 4), seed=n) for n in ASKED]
    place = find_place(lit, ASKED, [NUMBERS], ROUGH)
    assert place.clear and place.ahead == 0 and place.score > 0.9


def test_smaller_letters_from_an_earlier_print():
    place = find_place(photos(NAMES, ASKED, letters=32.7), ASKED, [NAMES], ROUGH)
    assert place.clear and place.ahead == 0


def test_a_drum_that_repeats_itself_is_unclear():
    twice = make_drums({"digit": [{"kind": "text", "text": str(n % 5)} for n in range(10)]})[0]
    place = find_place(photos(twice, [1, 2, 3]), [1, 2, 3], [twice], ROUGH)
    assert not place.clear


def test_flaps_of_another_app_are_unclear():
    other = make_drums({"digit": [{"kind": "text", "text": letter} for letter in "ABCDEFGHJKLMN"]})[0]
    assert not find_place(photos(other, ASKED), ASKED, [NUMBERS], ROUGH).clear


def test_too_little_artwork_gives_nothing():
    icons = make_drums({"digit": [{"kind": "symbol", "symbol": str(n)} for n in range(12)] + [{"kind": "divider"}]})
    assert find_place(photos(NUMBERS, ASKED), ASKED, icons, ROUGH) is None


@pytest.mark.parametrize("item", [{"kind": "symbol", "symbol": "ball"}, {"kind": "blank"}], ids=["icons", "blanks"])
def test_a_drum_with_nothing_to_line_up_gives_nothing(item):
    drum = make_drums({"digit": [item] * 13})
    assert find_place(photos(NUMBERS, ASKED), ASKED, drum, ROUGH) is None
    assert find_place(photos(NUMBERS, ASKED), ASKED, [*drum, NUMBERS], ROUGH).drum is NUMBERS


def test_only_drums_that_fit_the_box():
    assert fitting([NAMES, NUMBERS], (0, 0, 300, 100)) == [NAMES]
    assert fitting([NAMES, NUMBERS], (0, 0, 60, 100)) == [NUMBERS]
