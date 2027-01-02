"""A drawn Split-Flap-Display with two rows, both display and camera. It tests the logic, not real pictures."""

import random
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw

from ..artwork import font
from .board import LETTERS, Status
from .letters import default_flaps

WIDTH, HEIGHT = 80, 116  # pixels of a flap
SLIDE = 12  # pixels a letter moves down before the next flap falls, as on a real display
MAGNET, STEPS = 730, 2048  # what the firmware assumes until it is told otherwise


@lru_cache
def print_flap(letter, default=True):
    """One letter, 0 to 1: as on the default flaps if they have it, else in another font."""
    if default and letter in LETTERS[37]:
        flap = default_flaps(LETTERS[37])[0].flaps[LETTERS[37].index(letter)]
        ink = next(iter(flap.prints.values()))
        high = 2 * round(WIDTH * ink.shape[0] / ink.shape[1] / 2)
        edge = (HEIGHT - high) // 2
        ink = cv2.resize(ink, (WIDTH, high), interpolation=cv2.INTER_AREA)
        return np.pad(ink, ((edge, edge), (0, 0))).astype(np.float32) / 255
    face, _, middle = font()
    big = Image.new("L", (WIDTH * 5, HEIGHT * 5))
    ImageDraw.Draw(big).text((WIDTH * 2.5, HEIGHT * 2.5 - middle), letter, 255, face, anchor="ma")
    return cv2.resize(np.asarray(big), (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


class Drum:
    """One module: a drum that isn't perfect, and what the firmware thinks of it."""

    def __init__(self, rng, letters, worst, uneven):
        self.letters = letters
        self.printed = list(range(len(letters)))  # the flap in each place: change it to put in a wrong one
        self.turned = set()  # the places with a flap that is in back to front
        self.turn = rng.choice((STEPS, STEPS, STEPS - 10))  # not every motor of this kind has the same gears
        self.flap = self.turn / len(letters)
        # Without calibration the firmware puts the middle of the first flap here.
        first = -MAGNET + (rng.uniform(-worst, worst) - 0.5) * self.flap
        self.starts = [
            (first + i * self.flap + rng.uniform(-uneven, uneven) * self.flap) % self.turn for i in range(len(letters))
        ]
        self.angle = rng.randrange(self.turn)  # steps after the magnet, really
        self.position = 0  # the same, as counted by the firmware
        self.last_turn, self.lost, self.enabled = 0, 0, True
        self.steps, self.homing = STEPS, False
        self.saved = {"stepsPerRot": 0, "flaps": []}  # 0 and none: as the firmware assumes

    def home(self):
        self.angle = self.position = 0

    def jog(self, steps):
        if self.homing:  # by way of the magnet, to where it was sent
            self.angle = self.position = (self.position + steps) % self.steps
            self.homing = False
            return
        to_magnet = self.turn - self.angle
        if steps < to_magnet:
            self.angle += steps
            self.position = (self.position + steps) % self.steps
            return
        error = self.steps - (self.position + to_magnet)  # at the magnet the firmware corrects its count
        left = max(steps - to_magnet - error, 0)
        self.angle = self.position = left
        self.last_turn = self.turn

    def shows(self):
        """The flap that is up, and how far it is on its way to the next one."""
        since = [(self.angle - start) % self.turn for start in self.starts]
        flap = int(np.argmin(since))
        return flap, since[flap] / self.flap

    def save(self, calibration):
        self.saved = dict(calibration)
        steps = calibration["stepsPerRot"] or STEPS
        self.homing = steps != self.steps  # its position was counted on another scale
        self.steps, self.position = steps, self.position % steps

    def stops(self):
        if self.saved["flaps"]:
            return tuple(flap % self.steps for flap in self.saved["flaps"])
        return tuple(
            int(int(i * self.steps / len(self.letters)) - MAGNET) % self.steps for i in range(len(self.letters))
        )


class SimDisplay:
    def __init__(self, seed=0, flaps=37, columns=8, worst=1.4, uneven=0.2, noise=4, daylight=8, default=True):
        rng = random.Random(seed)
        self.letters, self.columns, self.noise, self.daylight = LETTERS[flaps], columns, noise, daylight
        self.pixels = np.random.default_rng(seed)
        self.drums = {n: Drum(rng, self.letters, worst, uneven) for n in range(1, 2 * columns + 1)}
        self.moves, self.default = 0, default  # default: with the default letters

    def modules(self):
        return [
            Status(n, d.enabled, d.position, d.last_turn, d.steps, d.lost, d.stops()) for n, d in self.drums.items()
        ]

    def layout(self):
        return [(n, (n - 1) // self.columns + 1, (n - 1) % self.columns + 1) for n in self.drums]

    def home(self):
        self.moves += 1
        for drum in self.drums.values():
            if drum.enabled:
                drum.home()

    def jog(self, steps):
        self.moves += 1
        for number, count in steps.items():
            if self.drums[number].enabled:
                self.drums[number].jog(count)

    def calibration(self, number):
        return self.drums[number].saved

    def save(self, calibrations):
        for number, calibration in calibrations.items():
            self.drums[number].save(calibration)

    def stop(self):
        pass

    def close(self):
        pass

    def window(self, number):
        """Where a module's flap is in the picture: x, y, width, height."""
        row, column = divmod(number - 1, self.columns)
        return 40 + column * (WIDTH + 24), 40 + row * (HEIGHT + 90), WIDTH, HEIGHT

    def shows(self, number):
        """The flap a module has up, and how far it is on its way to the next one, 0 to 1."""
        return self.drums[number].shows()

    def ink(self, number, place):
        """What the flaps at a place of a drum show: a top half, and the bottom half on the back of the one before."""
        drum, split = self.drums[number], HEIGHT // 2

        def half(place, back):
            turned = place in drum.turned
            letter = (drum.printed[place] + (back != turned)) % len(drum.printed)
            ink = print_flap(self.letters[letter], self.default)
            return ink[::-1, ::-1] if turned else ink

        return np.vstack([half(place, False)[:split], half((place - 1) % len(drum.printed), True)[split:]])

    def picture(self):
        image = np.full((2 * (HEIGHT + 90) + 10, self.columns * (WIDTH + 24) + 70), 45, np.float32)
        for number in self.drums:
            x, y, width, height = self.window(number)
            flap, part = self.shows(number)
            slide = np.float32([[1, 0, 0], [0, 1, SLIDE * (part - 0.5)]])
            ink = cv2.warpAffine(self.ink(number, flap), slide, (width, height))
            image[y : y + height, x : x + width] = 25 + 200 * ink
        image += self.pixels.uniform(-self.daylight, self.daylight)
        noisy = image[..., None] + self.pixels.normal(0, self.noise, (*image.shape, 3))
        return np.clip(noisy, 0, 255).astype(np.uint8)
