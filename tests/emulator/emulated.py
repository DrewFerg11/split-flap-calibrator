"""The real firmware as a board: a wall of split-flap-emulator, and a camera that draws where its drums really are."""

import re
import socket

import serial

from split_flap_calibrator.board import SerialBoard
from split_flap_calibrator.measure import wait_idle
from split_flap_calibrator.sim import SimBoard

PLACED = re.compile(r"\[(\d+)\] position (\d+) in its row .* uid (\w+)-")


class EmulatedBoard(SerialBoard):
    def __init__(self, host="localhost", port=5601, may_save=False):
        self.may_save = may_save
        self.port = serial.serial_for_url(f"socket://{host}:{port}", timeout=0.05)
        self.port.write(b"enum\n")
        reply = b""
        while b"modules placed" not in reply:
            reply += self.port.read(4096)
        self.numbers = {}  # address: the emulator's own number for that module
        for address, _, uid in PLACED.findall(reply.decode()):
            # The firmware prints four bytes as one little-endian number: bridge.py's 00 01 ab ab reads abab0100 here.
            row, column = int(uid[6:8], 16), int(uid[4:6], 16)
            self.numbers[int(address)] = row * 3 + column + 1


class EmulatedCamera(SimBoard):
    """Draws the flap each drum has up. Its flaps are fitted up to 1.5 flaps away from where the firmware expects."""

    def __init__(self, board, host="localhost", port=5602, seed=0, **options):
        super().__init__(seed, **options)
        self.board, self.places = board, socket.create_connection((host, port)).makefile("rw")
        self.fitted = {}
        for address in board.numbers:
            board.move(address, "home")
        for address, status in wait_idle(board, list(board.numbers)).items():
            self.fitted[address] = self.turned(address) - (status.flap - self.early[address])
        self.early = {address: self.early[address] for address in board.numbers}

    def ask(self, request):
        self.places.write(request + "\n")
        self.places.flush()
        reply = self.places.readline().split()
        assert reply[0] == "ok", reply
        return reply

    def turned(self, address):
        """How far the drum has really turned, in flaps."""
        return int(self.ask(f"state {self.board.numbers[address]}")[4]) / 1e6

    def fault(self, address, name):
        """Break or repair a module, 0.3 s of the emulator's time from now."""
        number = self.board.numbers[address]
        self.ask(f"fault {number} {int(self.ask(f'state {number}')[1]) + 300_000_000} {name}")

    def shown(self, address):
        return self.turned(address) - self.fitted[address]

    def place(self, address):
        return self.board.numbers[address]
