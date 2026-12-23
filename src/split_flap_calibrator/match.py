"""Which flap is this? Compares pictures of a module with the artwork of a drum. No camera, no board."""

from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from .artwork import HALF, LETTERS, Drum

COARSE, FINE = 1, 2  # pixels per mm for finding the place and for scoring each half
# How far to look: camera pixels per mm as a share of the first guess, mm from its middle, and mm a step.
FIRST = np.linspace(0.74, 1.26, 14), 8, 2
CLOSER = np.linspace(0.97, 1.03, 7), 3, 1
USUAL = 0.95  # what an earlier letter height counts for: a small print close by looks like a large one far away
WIGGLE = 1.0  # mm a half may sit off its place: a stop is never exactly in the middle
SPLIT = 0.8  # mm next to the split left out: there is a gap and a shadow
FAINT = 0.04  # ink share that hardly counts, so two nearly blank halves are alike
LEAST_SCORE, LEAST_MARGIN = 0.75, 0.1  # a place below either is unclear
KNOWN = 0.6  # the share of the pictures a place has to explain: some flaps may have no artwork


@dataclass(frozen=True)
class View:
    """Where a module's flaps are in its pictures."""

    scale: float  # camera pixels per mm
    x: float  # the middle of the flap
    y: float  # the split


@dataclass(frozen=True)
class Place:
    """The drum and the turn that explain a module's pictures best."""

    drum: Drum
    ahead: int  # the flap shown is the flap the module reports plus this
    view: View
    score: float  # 1 is a perfect match
    margin: float  # how much worse the next best answer is

    @property
    def clear(self):
        return self.score >= LEAST_SCORE and self.margin >= LEAST_MARGIN


def guess_view(box):
    """A first guess from the box that changed: about one letter high, with the split in its middle."""
    x, y, width, height = box
    return View(height / LETTERS[0], x + width / 2, y + height / 2)


def brightness(picture):
    """The brightest of the three colors, so every color of ink stands out from black."""
    return picture.max(axis=2).astype(np.float32)


def flatten(photo, view, width, detail, around):
    """The flap seen straight on, `detail` pixels per mm, with `around` mm extra on every side."""
    size = (round(width * detail) + 2 * round(around * detail), 2 * round((HALF + around) * detail))
    step = view.scale / detail
    move = np.float32([[step, 0, view.x - step * (size[0] - 1) / 2], [0, step, view.y - step * (size[1] - 1) / 2]])
    if step > 1:
        photo = cv2.GaussianBlur(photo, (0, 0), step / 2.5)
    return cv2.warpAffine(
        photo, move, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE
    )


@lru_cache(maxsize=16)
def shrink(drum, detail):
    """Every flap's artwork at a camera's size, as [{letter height: ink}]."""
    size = (round(drum.width * detail), round(2 * HALF * detail))
    return [
        {
            letters: cv2.GaussianBlur(
                cv2.resize(art, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (3, 3), 0
            )
            for letters, art in flap.prints.items()
        }
        for flap in drum.flaps
    ]


@lru_cache(maxsize=16)
def patterns(drum):
    """The artwork for lining up: one row for each letter height of each flap, and the rows of every flap."""
    rows, owners = [], [[] for _ in drum.flaps]
    for flap, arts in enumerate(shrink(drum, COARSE)):
        for letters, art in arts.items():
            if art.std() > 0.02:  # a plain flap doesn't show where it is
                owners[flap].append(len(rows))
                rows.append(
                    (art - art.mean()).ravel() / np.linalg.norm(art - art.mean()) * (letters == LETTERS[0] or USUAL)
                )
    return np.float32(rows), owners


def line_up(photos, flaps, drum, view, reach, turns):
    """For each turn of the drum, (score, turn, view) of the best match. All the photos share one view."""
    rows, owners = patterns(drum)
    if not len(rows):  # no artwork, or only plain flaps
        return []
    scales, search, step = reach
    size = (round(2 * HALF * COARSE), round(drum.width * COARSE))
    best = {ahead: (-1.0, ahead, view) for ahead in turns}
    for scale in view.scale * scales:
        likeness = []  # for each photo: how much every flap looks like it, at every position
        for photo in photos:
            flat = flatten(photo, View(scale, view.x, view.y), drum.width, COARSE, search)
            windows = np.lib.stride_tricks.sliding_window_view(flat, size)[:: step * COARSE, :: step * COARSE]
            across = windows.shape[:2]
            windows = windows.reshape(-1, size[0] * size[1])
            windows = windows - windows.mean(axis=1, keepdims=True)
            windows /= np.maximum(np.linalg.norm(windows, axis=1, keepdims=True), 1)
            by_row = windows @ rows.T
            likeness.append([by_row[:, own].max(axis=1) if own else np.zeros(len(by_row)) for own in owners])
        for ahead in turns:
            total = sum(like[(flap + ahead) % len(owners)] for like, flap in zip(likeness, flaps, strict=True))
            if total.max() / len(photos) > best[ahead][0]:
                y, x = np.unravel_index(total.argmax(), across)
                moved = View(scale, view.x + (x * step - search) * scale, view.y + (y * step - search) * scale)
                best[ahead] = (float(total.max()) / len(photos), ahead, moved)
    return sorted(best.values(), key=lambda match: -match[0])


def light(half):
    """The brightness of black and of print along a half flap. half: (photos, rows, columns)."""

    def smooth(line, weight, sigma):
        blurred = cv2.GaussianBlur(np.float32([line * weight, weight]), (0, 0), sigma, sigmaY=0.01)
        return blurred[0] / np.maximum(blurred[1], 1e-6)

    dark = np.percentile(half, 15, axis=(0, 1))
    black = smooth(dark, np.ones_like(dark), 5 * FINE)
    printed = np.percentile(half, 98, axis=(0, 1))
    full = max(np.percentile(half, 98) - np.median(black), 20)
    # Columns that never held any print say nothing about how bright print is there.
    weight = np.where(printed - black > 0.6 * full, 1.0, 0) + 1e-3 * (printed - black > 0.3 * full)
    contrast = smooth(printed - black, weight, 20 * FINE) if weight.any() else np.full_like(black, full)
    return black, np.maximum(contrast, 0.5 * full)


def even_light(photos, view, width):
    """The photos made equally bright, going by the enclosure around the flaps: it never changes, only the light does.

    Daylight on the display adds about the same to black and to print, so the difference is taken off, not scaled.
    """
    levels = []
    for photo in photos:
        flat = flatten(photo, view, width, 1, 6)
        flat[4:-4, 4:-4] = np.nan  # leaves a frame from 2 to 6 mm outside the flap
        levels.append(float(np.nanmedian(flat)))
    return [photo + (np.median(levels) - level) for photo, level in zip(photos, levels, strict=True)]


def read_ink(photos, view, width):
    """The photos as ink, 0 for the black of the flap to 1 for the print. Light is measured from the photos together."""
    flats = np.stack([flatten(p, view, width, FINE, WIGGLE) for p in even_light(photos, view, width)])
    middle = flats.shape[1] // 2
    halves = []
    for half in (flats[:, :middle], flats[:, middle:]):
        black, contrast = light(half)
        halves.append(np.clip(((half - black) / contrast - 0.15) / 0.75, 0, 1))
    return np.concatenate(halves, axis=1).astype(np.float32)


def alike(photo, art):
    """1 = the same print, 0 = nothing in common. The photo has WIGGLE mm more than the artwork on every side."""
    edge = round(WIGGLE * FINE)
    inside = photo[edge:-edge, edge:-edge]
    apart = float(cv2.matchTemplate(photo, art, cv2.TM_SQDIFF).min())
    return 1 - apart / (float((inside**2).sum() + (art**2).sum()) + FAINT * art.size)


def score(photo_ink, arts):
    """How well the top and the bottom half match a flap. Each half may have its own letter height."""
    if not arts:
        return None
    edge, gap = round(WIGGLE * FINE), round(SPLIT * FINE)
    in_photo, in_art = photo_ink.shape[0] // 2, round(HALF * FINE)
    top, bottom = photo_ink[: in_photo - gap + edge], photo_ink[in_photo + gap - edge :]
    return (
        max(alike(top, art[: in_art - gap]) for art in arts.values()),
        max(alike(bottom, art[in_art + gap :]) for art in arts.values()),
    )


def fitting(drums, box):
    """The drums with flaps about as wide as the box that changed."""
    wide = box[2] > 1.3 * box[3]
    return [drum for drum in drums if (drum.width > 1.3 * LETTERS[0]) == wide]


def find_place(photos, flaps, drums, view, tries=6):
    """What a module shows. flaps[i]: the flap it reported in photos[i]. view: a first guess, see guess_view.

    None when too few of the flaps have artwork.
    """
    found = []
    for drum in drums:
        drawn = shrink(drum, FINE)
        for _, ahead, near in line_up(photos, flaps, drum, view, FIRST, range(len(drawn)))[:tries]:
            _, _, at = line_up(photos, flaps, drum, near, CLOSER, [ahead])[0]
            inks = read_ink(photos, at, drum.width)
            scores = [score(ink, drawn[(flap + ahead) % len(drawn)]) for ink, flap in zip(inks, flaps, strict=True)]
            known = [s for s in scores if s]
            if len(known) >= KNOWN * len(photos):
                found.append((float(np.mean(known)), drum, ahead, at))
    if not found:
        return None
    found.sort(key=lambda f: -f[0])
    best, drum, ahead, at = found[0]
    return Place(drum, ahead, at, best, best - (found[1][0] if len(found) > 1 else 0))
