"""What every flap should look like, drawn from an app's flap list: white where it is printed, black elsewhere."""

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = files(__package__) / "fonts" / "league-gothic-latin-400-normal.woff2"
DETAIL = 6  # drawing pixels per mm, finer than any camera picture
HALF = 19.0  # mm of each half that is printed; the rest of the flap stays black
LETTERS = (38.0, 32.7)  # mm, the height of "0": today's flaps and the earlier ones
DIVIDER = 10.0  # mm, the height of the bar across the split
WIDTHS = {"name": 200.0, "header_name": 200.0, "digit": 33.0, "header_digit": 33.0}  # mm, by drum
WIDEST = {200.0: (187.7, 187.7), 33.0: (30.0, 26.6)}  # mm for one character and for more; wider text is squeezed
UNLIKE_FONT = set("↑↓←→")  # printed from other artwork than the font's


class ArtworkError(ValueError):
    pass


@dataclass(frozen=True)
class Flap:
    label: str
    prints: dict[float, np.ndarray]  # by letter height in mm: both halves, DETAIL pixels per mm. Empty without artwork


@dataclass(frozen=True, eq=False)  # compared by identity: a drum holds pictures
class Drum:
    name: str
    width: float  # mm
    flaps: tuple[Flap, ...]


def canvas(width):
    return np.zeros((round(2 * HALF * DETAIL), round(width * DETAIL)), np.uint8)


@lru_cache
def font():
    """The font, how many of its pixels one "0" is high, and where the middle of that "0" is."""
    face = ImageFont.truetype(str(FONT), 400)
    _, top, _, bottom = face.getbbox("0")
    return face, bottom - top, (top + bottom) / 2


def draw_text(text, width, letters):
    face, zero, middle = font()
    drawn = Image.new("L", (round(face.getlength(text)) + 200, 2 * zero), 0)
    ImageDraw.Draw(drawn).text((100, zero - middle), text, font=face, fill=255)
    left, _, right, _ = drawn.getbbox()
    scale = letters * DETAIL / zero
    wide = max(1, round(min((right - left) * scale, WIDEST[width][len(text) > 1] * DETAIL)))
    ink = np.array(drawn)[:, left:right]
    small = cv2.resize(ink, (wide, round(2 * zero * scale)), interpolation=cv2.INTER_AREA)
    art = canvas(width)
    x, y = (art.shape[1] - wide) // 2, (small.shape[0] - art.shape[0]) // 2
    art[:, x : x + wide] = small[y : y + art.shape[0]]
    return art


def draw_outline(item, face_width, width):
    """An outline is a list of closed lines in mm: x from the flap's left edge, y up from the split."""
    art = canvas(width)
    if "colour" in item:
        art[:] = 255
    shift = (width - face_width) / 2
    lines = [
        np.round([((x + shift) * DETAIL * 16, (HALF - y) * DETAIL * 16) for x, y in line["pts"]]).astype(np.int32)
        for line in item["contours"]
    ]
    if lines:
        cv2.fillPoly(art, lines, 255, cv2.LINE_AA, shift=4)  # a line inside another one makes a hole
    return art


def draw_item(item, width, letters):
    """The artwork of one entry of a flap list, or None if the list alone doesn't say what it looks like."""
    kind = item["kind"]
    if kind == "text":
        return None if UNLIKE_FONT & set(item["text"]) else draw_text(item["text"], width, letters)
    art = canvas(width)
    if kind in ("blank", "open"):
        return art
    if kind == "colour":
        art[:] = 255
        return art
    if kind == "divider":
        bar = round(DIVIDER / 2 * DETAIL)
        art[art.shape[0] // 2 - bar : art.shape[0] // 2 + bar] = 255
        return art
    return None


def label(item):
    return next((item[key] for key in ("text", "label", "symbol") if key in item), item["kind"])


def load_drums(flap_list, outlines=None):
    """Every drum in a flap list file. outlines: see make_drums."""
    return make_drums(json.loads(Path(flap_list).read_text("utf-8"))["drums"], outlines)


def make_drums(listed, outlines=None):
    """Drums from {drum name: its flaps in order}.

    outlines: {drum name: file} with the lines the flaps were printed from. They replace the drawn text at their own
    letter height, and they are the only way to check icons and arrows.
    """
    outlines = outlines or {}
    if unknown := outlines.keys() - listed.keys():
        raise ArtworkError(f"no such drum in the flap list: {', '.join(sorted(unknown))}")
    drums = []
    for name, items in listed.items():
        if name not in WIDTHS:
            raise ArtworkError(f"don't know how wide the flaps of drum {name} are")
        width, prints = WIDTHS[name], []
        for item in items:
            heights = LETTERS if item["kind"] == "text" else LETTERS[:1]  # the other kinds have no letters
            drawn = {height: draw_item(item, width, height) for height in heights}
            prints.append({height: art for height, art in drawn.items() if art is not None})
        if name in outlines:
            printed = json.loads(Path(outlines[name]).read_text("utf-8"))
            if len(printed["items"]) != len(items):
                raise ArtworkError(f"{name}: {len(items)} flaps in the list, {len(printed['items'])} in the outlines")
            for flap, line in zip(prints, printed["items"], strict=True):
                flap[printed["height"]] = draw_outline(line, printed["face"], width)
        drums.append(Drum(name, width, tuple(Flap(label(i), p) for i, p in zip(items, prints, strict=True))))
    return drums
