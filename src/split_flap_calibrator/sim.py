"""A drawn 3 x 3 board, both board and camera. Its pictures are cleaner than real ones: it tests the logic."""

import random
from functools import lru_cache

import cv2
import numpy as np

from .artwork import make_drums
from .board import Settings, Status

SCALE = 3  # pixels per mm
LEFT, ROW = (40, 700, 860), 170  # pixels: where a row's three modules start, and the height of a row
DROP = 2.5  # mm the hinge moves between two drops
WORDS = """
ALFA BRAVO CHARLIE DELTA ECHO FOXTROT GOLF HOTEL INDIA JULIETT KILO LIMA MIKE NOVEMBER OSCAR PAPA QUEBEC ROMEO
SIERRA TANGO UNIFORM VICTOR WHISKEY XRAY YANKEE ZULU AMBER BRONZE COPPER DENIM EBONY FUCHSIA GREEN HAZEL
INDIGO JADE KHAKI LILAC MAROON NAVY OLIVE PURPLE QUARTZ RUBY SILVER TEAL UMBER VIOLET WHITE YELLOW ZINC
""".split()


@lru_cache
def demo_drums():
    def texts(words):
        return [{"kind": "blank"}] + [{"kind": "text", "text": word} for word in words]

    return make_drums({"name": texts(WORDS), "digit": texts(str(n) for n in range(51))})


class SimBoard:
    """The left module of a row shows words, the other two show numbers."""

    def __init__(self, seed=0, worst=0.45, whole=1, noise=4, daylight=8):
        self.random, self.pixels, self.noise = random.Random(seed), np.random.default_rng(seed), noise
        self.daylight = daylight
        self.config = Settings(10856, 52, 8142)
        # Flaps each drum stops early.
        self.early = {a: self.random.uniform(-worst, worst) + self.random.randint(-whole, whole) for a in range(1, 10)}
        self.count = {a: self.random.randrange(self.config.cpr) for a in self.early}
        self.homed, self.commands = set(), []

    def drum(self, address):
        return demo_drums()[0 if address % 3 == 1 else 1]

    def window(self, address):
        """Where a module's flaps are in the picture: x, y, width, height."""
        flap = self.drum(address).flaps[0].prints[38.0]
        width, height = (round(side * SCALE / 6) for side in flap.shape[::-1])
        return LEFT[(address - 1) % 3], 30 + (address - 1) // 3 * ROW, width, height

    def flap(self, address):
        return (self.count[address] - self.config.foff) / self.config.counts_per_flap

    def move(self, address, command):
        self.commands.append(command)
        name, _, value = command.partition(" ")
        jitter = self.random.randint(-4, 4)
        if name == "home":
            self.count[address] = self.config.foff
            self.homed.add(address)
        elif name == "go":
            self.count[address] += int(value) + jitter
        elif name == "f":
            target = self.config.foff + int(value) * self.config.counts_per_flap
            self.count[address] += round((target - self.count[address]) % self.config.cpr) + jitter

    def status(self, address):
        return Status(
            True, self.flap(address) % self.config.flaps if address in self.homed else None, self.count[address]
        )

    def settings(self, address):
        return self.config

    def stop(self):
        pass

    def picture(self):
        image = np.full((ROW * 3 + 30, 1000), 45, np.float32)
        for address, early in self.early.items():
            x, y, width, height = self.window(address)
            true = self.flap(address) - early
            shown = round(true)
            art = self.drum(address).flaps[shown % self.config.flaps].prints[38.0]
            ink = cv2.resize(art, (width, height), interpolation=cv2.INTER_AREA) / 255
            slide = np.float32([[1, 0, 0], [0, 1, DROP * SCALE * (true - shown)]])
            image[y : y + height, x : x + width] = 25 + 200 * cv2.warpAffine(ink, slide, (width, height))
        image += self.pixels.uniform(-self.daylight, self.daylight)  # the same amount on black and on print
        noisy = image[..., None] + self.pixels.normal(0, self.noise, (*image.shape, 3))
        return np.clip(noisy, 0, 255).astype(np.uint8)
