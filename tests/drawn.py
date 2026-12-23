"""Drawn pictures of flaps, for testing without a camera."""

import cv2
import numpy as np

from split_flap_calibrator.artwork import DETAIL, make_drums
from split_flap_calibrator.match import View, brightness

VIEW = View(2.7, 330.0, 90.0)
WORDS = "ARSENAL BRENTFORD CHELSEA EVERTON FULHAM LEEDS LIVERPOOL NEWCASTLE SUNDERLAND TOTTENHAM MONDAY FRIDAY".split()


def texts(words):
    return [{"kind": "blank"}] + [{"kind": "text", "text": word} for word in words]


def drums():
    """A drum of words and one of numbers, 13 flaps each."""
    return make_drums({"name": texts(WORDS), "digit": texts(str(n) for n in range(12))})


def photo(art, view=VIEW, daylight=0.0, seed=0):
    """A camera picture of one flap in its enclosure. daylight is added to black and to print alike."""
    size = art.shape[::-1]
    step = view.scale / DETAIL
    move = np.float32([[step, 0, view.x - step * (size[0] - 1) / 2], [0, step, view.y - step * (size[1] - 1) / 2]])
    soft = cv2.GaussianBlur(art, (0, 0), DETAIL / view.scale / 2)
    ink = cv2.warpAffine(soft, move, (660, 180)) / 255
    inside = cv2.warpAffine(np.ones_like(art, np.float32), move, (660, 180))
    gray = 60 - 30 * inside + 130 * ink + daylight
    noise = np.random.default_rng(seed).normal(0, 4, (*gray.shape, 3))
    return brightness(np.clip(gray[..., None] + noise, 0, 255).astype(np.uint8))


def photos(drum, flaps, letters=38.0, **options):
    return [photo(drum.flaps[n].prints.get(letters, drum.flaps[n].prints[38.0]), seed=n, **options) for n in flaps]
