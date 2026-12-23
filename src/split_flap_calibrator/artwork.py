"""What every flap should look like, drawn from an app's flap list: white where it is printed, black elsewhere."""

import json
from contextlib import contextmanager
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


@dataclass(frozen=True)
class Size:
    """The flaps of one kind of module, mm."""

    width: float
    one: float  # the widest a single character is printed
    more: float  # the widest longer text is printed: beyond it, it is squeezed


NAME, DIGIT = Size(200.0, 187.7, 187.7), Size(33.0, 30.0, 26.6)
SIZES = {"name": NAME, "header_name": NAME, "digit": DIGIT, "header_digit": DIGIT}  # by drum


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


@lru_cache
def in_font(character):
    face = font()[0]
    return bytes(face.getmask(character)) != bytes(face.getmask("\uffff"))  # what it draws for one it doesn't have


def draw_text(text, size, letters):
    """The text as it is printed, or None when the font can't show it: arrows, some accents, or no text at all."""
    if not text.strip() or not all(map(in_font, text)):
        return None
    face, zero, middle = font()
    drawn = Image.new("L", (round(face.getlength(text)) + 200, 2 * zero), 0)
    ImageDraw.Draw(drawn).text((100, zero - middle), text, font=face, fill=255)
    left, _, right, _ = drawn.getbbox()
    scale = letters * DETAIL / zero
    wide = max(1, round(min((right - left) * scale, (size.more if len(text) > 1 else size.one) * DETAIL)))
    ink = np.array(drawn)[:, left:right]
    small = cv2.resize(ink, (wide, round(2 * zero * scale)), interpolation=cv2.INTER_AREA)
    art = canvas(size.width)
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


def draw_item(item, size, letters):
    """The artwork of one entry of a flap list, or None if the list alone doesn't say what it looks like."""
    kind = item["kind"]
    if kind == "text":
        return draw_text(item["text"], size, letters)
    art = canvas(size.width)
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


@contextmanager
def reading(what):
    """Turns the many ways a file can have the wrong shape into one error that says which file it was."""
    try:
        yield
    except ArtworkError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        raise ArtworkError(f"{what} doesn't have the expected shape ({type(error).__name__}: {error})") from error


def load_drums(flap_list, outlines=None):
    """Every drum in a flap list file. outlines: see make_drums."""
    with reading(flap_list):
        listed = json.loads(Path(flap_list).read_text("utf-8"))["drums"]
    return make_drums(listed, outlines)


def make_drums(listed, outlines=None):
    """Drums from {drum name: its flaps in order}.

    outlines: {drum name: file} with the lines the flaps were printed from. They replace the drawn text at their own
    letter height, and they are the only way to check icons and arrows.
    """
    outlines = outlines or {}
    with reading("the flap list"):
        if not listed:
            raise ArtworkError("there are no drums in the flap list")
        if unknown := outlines.keys() - listed.keys():
            raise ArtworkError(f"no such drum in the flap list: {', '.join(sorted(unknown))}")
        return [make_drum(name, items, outlines.get(name)) for name, items in listed.items()]


def make_drum(name, items, outline=None):
    if name not in SIZES:
        raise ArtworkError(f"don't know how wide the flaps of drum {name} are")
    if not items:
        raise ArtworkError(f"drum {name} has no flaps in the flap list")
    size, prints = SIZES[name], []
    for item in items:
        heights = LETTERS if item["kind"] == "text" else LETTERS[:1]  # the other kinds have no letters
        drawn = {height: draw_item(item, size, height) for height in heights}
        prints.append({height: art for height, art in drawn.items() if art is not None})
    if outline:
        with reading(outline):
            add_outlines(name, items, prints, json.loads(Path(outline).read_text("utf-8")))
    return Drum(name, size.width, tuple(Flap(label(i), p) for i, p in zip(items, prints, strict=True)))


def add_outlines(name, items, prints, printed):
    if len(printed["items"]) != len(items):
        raise ArtworkError(f"{name}: {len(items)} flaps in the list, {len(printed['items'])} in the outlines")
    for number, (item, line) in enumerate(zip(items, printed["items"], strict=True)):
        art = draw_outline(line, printed["face"], SIZES[name].width)
        if art.any() == (item["kind"] in ("blank", "open")):
            raise ArtworkError(f"{name}: flap {number} ({label(item)}) is blank in only one of list and outlines")
        prints[number][printed["height"]] = art
