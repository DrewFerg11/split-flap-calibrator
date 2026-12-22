"""A drawn 3 x 3 board, both board and camera. Its pictures are cleaner than real ones: it tests the logic."""

import random

import cv2
import numpy as np

from .board import Settings, Status


class SimBoard:
    def __init__(self, seed=0, worst=0.45, noise=4):
        self.random, self.pixels, self.noise = random.Random(seed), np.random.default_rng(seed), noise
        self.config = Settings(10856, 52, 8142)
        self.early = {a: self.random.uniform(-worst, worst) for a in range(1, 10)}  # flaps each drum stops early
        self.count = {a: self.random.randrange(self.config.cpr) for a in self.early}
        self.homed, self.commands = set(), []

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
        image = np.full((900, 1000, 3), 25, np.uint8)
        for address, early in self.early.items():
            x, y = 40 + (address - 1) % 3 * 320, 30 + (address - 1) // 3 * 290
            true = self.flap(address) - early
            shown = round(true)
            cv2.rectangle(image, (x, y), (x + 200, y + 240), (12, 12, 12), -1)
            place = (x + 15, y + 165 + round(8 * (true - shown)))
            cv2.putText(image, f"{shown % self.config.flaps:02d}", place, 0, 4.4, (235, 235, 235), 16)
        return np.clip(image + self.pixels.normal(0, self.noise, image.shape), 0, 255).astype(np.uint8)
