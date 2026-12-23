"""The measuring maths. Pictures and encoder counts in, numbers out: no camera, no board."""

import math
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Spot:
    """One place on a drum: the stop half way between two flap drops."""

    reads: float  # the flap number the module reports at the half-way point
    window: float  # counts between the two drops
    plus_minus: float  # how finely the nudges could place the half-way point, counts
    middle: float = 0.0  # the encoder count of the half-way point


@dataclass(frozen=True)
class Offset:
    """How far a module stops from the middle, from several spots. Whole flaps are not known from this alone."""

    early: float  # flaps, -0.5 to 0.5: above 0 the module stops too early
    spread: float  # flaps, the furthest any spot is from the average


def soft_gray(picture):
    return cv2.GaussianBlur(cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY), (5, 5), 0)


def locate(before, after, minimum_area=400):
    """The box (x, y, width, height) that changed when one module moved, or None."""
    changed = (cv2.absdiff(soft_gray(before), soft_gray(after)) > 30).astype(np.uint8)
    joined = cv2.morphologyEx(changed, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(joined)
    if count < 2:
        return None
    x, y, width, height, area = stats[1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))]
    return (int(x), int(y), int(width), int(height)) if area > minimum_area else None


def change(before, after, box):
    """Average brightness change inside a box."""
    x, y, width, height = box
    crop = np.s_[y : y + height, x : x + width]
    return float(cv2.absdiff(soft_gray(before[crop]), soft_gray(after[crop])).mean())


def find_drops(changes, counts):
    """Encoder counts where a flap fell, as (count, plus or minus). changes[i] is from counts[i] to counts[i + 1]."""
    values = np.array(changes)
    base = np.median(values)
    noise = np.median(np.abs(values - base)) + 0.3
    limit = max(base + 6 * noise, base + 0.3 * (values.max() - base))
    return [
        ((counts[i] + counts[i + 1]) / 2, abs(counts[i + 1] - counts[i]) / 2) for i in np.flatnonzero(values > limit)
    ]


def find_spot(changes, counts, flap_at, counts_per_flap):
    """The first pair of drops about one flap apart, or None. flap_at(count) is the flap the module reports there."""
    drops = find_drops(changes, counts)
    for (first, a), (second, b) in zip(drops, drops[1:], strict=False):
        if 0.75 * counts_per_flap < second - first < 1.25 * counts_per_flap:
            middle = (first + second) / 2
            return Spot(flap_at(middle), second - first, (a + b) / 2, middle)
    return None


def steady_pictures(spot, counts, counts_per_flap):
    """The pictures taken with a flap about half way between two drops, as (picture number, flap reported at that stop).

    counts[i] belongs to picture i. Gives the flap of the spot and, where the nudges reached them, the ones either side.
    """
    found = []
    for flaps in (-1, 0, 1):
        away = np.abs(np.array(counts) - (spot.middle + flaps * counts_per_flap))
        if away.min() < 0.2 * counts_per_flap:
            found.append((int(away.argmin()), spot.reads + flaps))
    return found


def combine(spots):
    """Average the spots round the drum. Averages the part of a flap as an angle, so 0.45 and -0.45 give 0.5, not 0."""
    angles = [2 * math.pi * s.reads for s in spots]
    x, y = sum(map(math.cos, angles)), sum(map(math.sin, angles))
    early = math.atan2(y, x) / (2 * math.pi)
    return Offset(early, max(abs((s.reads - early + 0.5) % 1 - 0.5) for s in spots))


def new_foff(foff, reads, shown, counts_per_flap, flaps):
    """The offset that makes the place where the module reports `reads` the middle of flap `shown`."""
    early = (reads - shown + flaps / 2) % flaps - flaps / 2
    return round(foff + early * counts_per_flap)
