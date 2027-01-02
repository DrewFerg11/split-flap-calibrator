"""The measuring maths for a whole drum. Steps and brightness in, flap positions out: no camera, no display."""

import numpy as np

SAME = 0.45  # flaps: two changes closer together than this are one flap falling
LONGEST = 1.7  # flaps between two drops; the widest on a real display was 1.4
CLEAR = 2.0  # times stronger than everything else a falling flap has to show
SLIDE = 0.06  # of the height: on a real display a letter slides down by 0.1 before the next flap falls, 0.05 each way
EMPTY = 0.5  # the blank flap has at most this part of the contrast of the next emptiest one
LOOK = "does a flap stick, or did the light change?"


class Unclear(ValueError):
    """The pictures don't say for certain where the flaps are."""


def between(starts, ends, turn):
    """The middle of each nudge. A nudge past the magnet ends at a lower number than it starts."""
    starts, ends = np.asarray(starts, float), np.asarray(ends, float)
    return (starts + np.where(ends < starts, ends + turn, ends)) / 2 % turn


def apart(a, b, turn):
    """Steps between two places on the drum, the short way round."""
    return np.abs((a - b + turn / 2) % turn - turn / 2)


def find_drops(changes, places, turn, count):
    """Where each of the drum's `count` flaps falls, in order. changes[i] is how much changed at places[i]."""
    changes, places, flap = np.asarray(changes, float), np.asarray(places, float), turn / count
    drops = []
    for i in np.argsort(-changes):
        if len(drops) < count and all(apart(places[i], places[j], turn) > SAME * flap for j in drops):
            drops.append(i)
    others = [i for i in range(len(places)) if min(apart(places[i], places[j], turn) for j in drops) > 0.2 * flap]
    limit = CLEAR * np.percentile(changes[others], 95) if others else 0
    clear = sum(changes[i] > limit for i in drops)
    if clear < count:
        raise Unclear(f"saw only {clear} of its {count} flaps fall clearly: {LOOK}")
    found = np.sort(places[drops])
    if np.diff(found, append=found[0] + turn).max() > LONGEST * flap:
        raise Unclear(f"some of its flaps fell together, or not at all: {LOOK}")
    return found


def middles(starts, turn):
    """Half way between each flap's drop and the next one's."""
    return (starts + (np.roll(starts, -1) - starts) % turn / 2) % turn


def changed(before, after):
    """How much the picture of one module changed. A letter that slid up or down a little is still the same one, and
    brighter or darker light all over doesn't count either."""
    before, after = before.astype(np.float32), after.astype(np.float32)
    height = len(before)
    reach = round(SLIDE * height)
    inner = before[reach : height - reach]
    return min(float((after[top : top + len(inner)] - inner).std()) for top in range(2 * reach + 1))


def contrasts(pictures):
    """How much is printed on each flap. Only looks where the flaps differ: the rest can be the frame."""
    pictures = np.asarray(pictures, np.float32)
    differs = pictures.std(axis=0)
    return [float(picture[differs > differs.max() / 2].std()) for picture in pictures]


def find_blank(contrasts):
    """Which flap is the blank one. A drum has exactly one, and the order is fixed, so that gives all the others."""
    first, second = np.argsort(contrasts)[:2]
    if contrasts[first] > EMPTY * contrasts[second]:
        raise Unclear("can't tell which of its flaps is the blank one: is there a reflection on it?")
    return int(first)


def read_drum(changes, places, pictures, turn, count, first):
    """Where each letter starts to show, and a picture of each. pictures[i] was taken at places[i][1].

    first: tells which of the pictures of all the flaps shows the first letter, the blank one.
    """
    drops = find_drops(changes, between(*zip(*places, strict=True), turn), turn, count)
    taken = np.array([end for _, end in places], float)
    seen = [pictures[int(np.argmin(apart(taken, middle, turn)))] for middle in middles(drops, turn)]
    blank = first(seen)
    return np.roll(drops, -blank), seen[blank:] + seen[:blank]
