import numpy as np
import pytest

from split_flap_calibrator.split_flap_display import page
from split_flap_calibrator.split_flap_display.board import LETTERS
from split_flap_calibrator.split_flap_display.calibrate import calibrate
from split_flap_calibrator.split_flap_display.cli import run
from split_flap_calibrator.split_flap_display.letters import default_flaps, find_faults, recognize
from split_flap_calibrator.split_flap_display.measure import measure
from split_flap_calibrator.split_flap_display.sim import HEIGHT, WIDTH, SimDisplay, print_flap

BOX = 0, 17, WIDTH, HEIGHT - 34  # about where the letters are in a drawn flap
SPLIT = HEIGHT // 2
L = LETTERS[37]


def drawn(letters=L, default=True):
    """A picture of every flap of a drum, with some noise."""
    noise = np.random.default_rng(0)
    return [25 + 200 * print_flap(x, default) + noise.normal(0, 4, (HEIGHT, WIDTH)) for x in letters]


def faults(photos, letters=L):
    return {f.name: f.problem for f in find_faults(photos, recognize(photos, letters, BOX))}


def test_the_shapes_are_there_for_all_37_letters():
    drum, height = default_flaps(L)
    assert [flap.label for flap in drum.flaps] == list(L) and 30 < height < 36
    empty = [flap.label for flap in drum.flaps if not next(iter(flap.prints.values())).any()]
    assert empty == [" "]


@pytest.mark.parametrize("first", [0, 1, 18, 36])
def test_the_place_on_the_drum_is_found_from_any_flap_on(first):
    photos = drawn()
    place = recognize(photos[first:] + photos[:first], L, BOX)
    assert place.ahead == first
    assert not find_faults(photos, recognize(photos, L, BOX))


def test_another_font_is_not_taken_for_the_default_flaps():
    assert recognize(drawn(default=False), L, BOX) is None


def test_a_flap_is_told_from_every_other_one():
    """Puts copies of other flaps in, from every distance away: each picture set tests 12 wrong flaps at once."""
    photos = drawn()
    place = recognize(photos, L, BOX)
    for step in range(1, 37):
        changed, expected = [photo.copy() for photo in photos], {}
        for n in range(step % 3, 34, 3):  # a flap's two halves are in two pictures, so not every flap at once
            other = (n + step) % 37
            changed[n][:SPLIT] = photos[other][:SPLIT]
            changed[n + 1][SPLIT:] = photos[(other + 1) % 37][SPLIT:]
            name, looks = (f"{L[k]}/{L[(k + 1) % 37]}".replace(" ", "blank") for k in (n, other))
            expected[name] = f"this is the {looks} flap"
        assert {f.name: f.problem for f in find_faults(changed, place)} == expected


def test_a_flap_that_is_in_back_to_front():
    """As tried on a real display with the 8/9 flap, which then looked like a 6 and an 8."""
    photos = drawn()
    place = recognize(photos, L, BOX)
    for start in range(3):
        changed = [photo.copy() for photo in photos]
        flipped = range(start, 36, 3)
        for n in flipped:
            changed[n][:SPLIT] = photos[n + 1][SPLIT:][::-1, ::-1]
            changed[n + 1][SPLIT:] = photos[n][:SPLIT][::-1, ::-1]
        found = {f.flap: f.problem for f in find_faults(changed, place)}
        assert found == dict.fromkeys(flipped, "it is in back to front")


def test_a_flap_without_print():
    photos = drawn()
    photos[5][:SPLIT] = photos[6][SPLIT:] = 25
    assert faults(photos) == {"E/F": "it is blank"}


def test_a_half_that_is_not_right():
    photos = drawn()
    photos[8][:SPLIT] = 25
    photos[21][SPLIT:] = photos[21][SPLIT:][::-1, ::-1].copy()  # upside down
    found = faults(photos)
    assert found["H/I"] == "the top of H is blank"
    assert set(found) == {"H/I", "T/U"}


def test_letters_without_a_default_flap_are_left_out():
    letters = LETTERS[48]
    display = SimDisplay(1, 48, columns=1)
    display.drums[2].printed[4] = 20
    first, second = measure(display, display, [1, 2])
    assert first.recognized and not first.faults and "".join(first.unchecked) == letters[37:]
    assert [(f.name, f.problem) for f in second.faults] == [("D/E", "this is the T/U flap")]


def test_one_module_is_enough_and_a_reflection_on_the_blank_flap_does_not_matter():
    display = SimDisplay(columns=1)
    picture = display.picture

    def shiny():
        image = picture()
        if display.shows(1)[0] == 0:
            x, y, width, _ = display.window(1)
            image[y + 30 : y + 50, x + 10 : x + width - 10] = 220
        return image

    display.picture = shiny
    (module,) = measure(display, display, [1])
    assert module.problem is None and module.recognized
    assert all(f.name in ("9/blank", "blank/A") for f in module.faults)
    display = SimDisplay(columns=1)
    drum = display.drums[1]
    away = np.abs((module.starts - np.array(drum.starts) + drum.turn / 2) % drum.turn - drum.turn / 2)
    assert away.max() < 6


def test_wrong_flaps_do_not_keep_a_module_from_being_calibrated(tmp_path, capsys):
    display = SimDisplay(columns=1)
    printed = display.drums[1].printed
    printed[3], printed[30] = printed[30], printed[3]
    modules, changes, _, _ = calibrate(display, display, [1, 2], tmp_path)
    assert [c.result for c in changes] == ["saved"] * 2
    assert {f.name for f in modules[0].faults} == {"C/D", "3/4"}
    assert run("measure", display, display, [1, 2], tmp_path) == 0
    printed = capsys.readouterr().out
    assert "module 1, flap C/D: this is the 3/4 flap" in printed
    assert "Compared with the default flaps: 1 of 2 modules have every flap right." in printed


def test_what_the_page_says(tmp_path):
    display = SimDisplay(columns=1)
    display.drums[1].printed[7] = 8
    display.drums[1].turned.add(20)
    first, second = page.work("calibrate", display, display, [1, 2], tmp_path, lambda text: None)["modules"]
    assert first["verdict"] == ("bad", "Adjusted, but 2 flaps are wrong") and first["checked"] == 37
    assert [(f["flap"], f["problem"]) for f in first["faults"]] == [
        ("G/H", "this is the H/I flap"),
        ("T/U", "it is in back to front"),
    ]
    assert second["verdict"] == ("good", "Adjusted, and every letter is right")
    first, second = page.work("measure", display, display, [1, 2], tmp_path, lambda text: None)["modules"]
    assert (first["verdict"], second["verdict"]) == (("bad", "2 flaps are wrong"), ("good", "Every letter is right"))


def test_what_the_page_says_about_another_font(tmp_path):
    display = SimDisplay(columns=1, default=False)
    for row in page.work("calibrate", display, display, [1, 2], tmp_path, lambda text: None)["modules"]:
        assert row["verdict"] == ("good", "Adjusted, and every flap is in its place") and not row["faults"]
