"""Which letter is on a flap, and is it the right flap? Compares pictures of a drum with the default flaps.

The shapes come from the print files of Split-Flap-Display, see LICENSE.md. tests/outline_flaps.py makes the file.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..artwork import LETTERS as HEIGHTS
from ..artwork import Drum, Flap, draw_outline
from ..faults import amount
from ..match import FINE, View, find_place, read_ink, score, shrink

SHAPES = Path(__file__).parent / "default-flaps.json"
SOME = 3  # every third picture is enough to tell where the drum is
# In 95 turns of real modules, each half scored at least 0.83 and no other flap came closer than 0.04.
GOOD, BETTER = 0.75, 0.03
EMPTY = 0.3  # a half with less than this part of its print is blank


@dataclass(frozen=True)
class Fault:
    """A printed flap that isn't right. It carries the top half of letter number `flap` and the bottom of the next."""

    flap: int
    name: str
    problem: str


@lru_cache
def default_flaps(letters):
    """The default flaps for these letters. A letter that isn't among them has no artwork. Also gives its height, mm."""
    printed = json.loads(SHAPES.read_text("utf-8"))
    shapes = {item["letter"]: draw_outline(item, printed["face"], printed["face"]) for item in printed["items"]}
    flaps = [Flap(letter, {HEIGHTS[0]: shapes[letter]} if letter in shapes else {}) for letter in letters]
    return Drum("default", printed["face"], tuple(flaps)), printed["height"]


def recognize(photos, letters, box):
    """Where the drum is, or None when these aren't clearly the default flaps in their right order.

    photos: one of each flap, in the order of the drum, starting with any of them. box: about where the letter is in
    them, as x, y, width, height.
    """
    drum, height = default_flaps(letters)
    some = range(0, len(photos), SOME)
    x, y, wide, high = box
    middle = View(high / height, x + wide / 2, y + high / 2)
    place = find_place([photos[i].astype(np.float32) for i in some], list(some), [drum], middle)
    return place if place and place.clear else None


def find_faults(photos, place):
    """The printed flaps that aren't right. photos[i] shows letter i, at the view of the place."""
    drum, drawn = place.drum, shrink(place.drum, FINE)
    count = len(drawn)
    inks = read_ink([photo.astype(np.float32) for photo in photos], place.view, drum.width)
    # A flap put in back to front shows the print of its other side, upside down.
    upside_down = [{height: art[::-1, ::-1].copy() for height, art in arts.items()} for arts in drawn]
    fits, turned = (
        np.array([[score(ink, arts) or (np.nan, np.nan) for arts in flaps] for ink in inks])
        for flaps in (drawn, upside_down)
    )
    names = ["blank" if flap.label == " " else flap.label for flap in drum.flaps]

    def both(n):
        return f"{names[n]}/{names[(n + 1) % count]}"

    faults = []
    for n in range(count):
        after = (n + 1) % count
        # How well the two halves that this flap shows fit every flap there is, and then every one back to front.
        halves = np.vstack(
            [
                np.stack([fits[n, :, 0], np.roll(fits[after, :, 1], -1)], axis=1),
                np.stack([np.roll(turned[n, :, 0], -1), turned[after, :, 1]], axis=1),
            ]
        )
        whole = np.nan_to_num(halves.mean(axis=1), nan=-1)
        other = int(whole.argmax())
        if halves[other].min() >= GOOD and whole[other] >= halves[n].mean() + BETTER:  # never true for a nan
            around, other = divmod(other, count)
            which = f"this is the {both(other)} flap" + (", back to front" if around else "")
            faults.append(Fault(n, both(n), "it is in back to front" if other == n else which))
            continue
        problems = []
        for side, letter in enumerate((n, after)):
            if halves[n, side] < GOOD:
                full = max(amount(art, side) for art in drawn[letter].values())
                empty = amount(inks[letter], side) < EMPTY * full
                where = f"the {('top', 'bottom')[side]} of {names[letter]}"
                problems.append((where, "is blank" if empty else "doesn't look right"))
        if [problem for _, problem in problems] == ["is blank"] * 2:
            faults.append(Fault(n, both(n), "it is blank"))
        elif problems:
            faults.append(Fault(n, both(n), ", ".join(f"{where} {problem}" for where, problem in problems)))
    return faults
