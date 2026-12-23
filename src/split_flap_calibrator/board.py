"""The controller's USB console. Reading and moving are always allowed; saving needs may_save, see offsets.py."""

import re
import time
from dataclasses import dataclass

ALLOWED = re.compile(r"^(x|(\d+ )?(s|cfg|ping|home|f \d+|go \d+))$")
MOVE = re.compile(r"^(home|f \d+|go \d+)$")
SAVED = ("foff", "lead")  # the only settings this tool ever writes
# "duty" follows the count, so matching it proves the whole number has arrived.
STATUS = re.compile(r"\[(\d+)\] (\w+)\s+(?:flap\s+([\d.]+)|not homed)\s+count\s+(-?\d+)\s+duty")
PING = re.compile(r"\[(\d+)\] (?:fw \d+\s+uid ([0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{8})\s|(no reply))")
SETTING = re.compile(r"^\s+(\w+)\s+(-?\d+)\s", re.M)


class BoardError(RuntimeError):
    pass


@dataclass(frozen=True)
class Status:
    idle: bool
    flap: float | None  # None until the module has homed
    count: int


@dataclass(frozen=True)
class Settings:
    cpr: int
    flaps: int
    foff: int

    @property
    def counts_per_flap(self):
        return self.cpr / self.flaps


def parse_status(text, address):
    for match in STATUS.finditer(text):
        if int(match[1]) == address:
            return Status(match[2] == "idle", float(match[3]) if match[3] else None, int(match[4]))
    return None


class SerialBoard:
    def __init__(self, port, may_save=False):
        import serial

        self.may_save = may_save
        self.port = serial.Serial()
        self.port.port, self.port.baudrate, self.port.timeout = port, 115200, 0.05
        self.port.dtr = self.port.rts = False  # opening the port must not reset the controller
        self.port.open()

    def close(self):
        self.port.close()

    def ask(self, line, wait=0.25, until=None):
        if not ALLOWED.match(line):
            raise ValueError(f"refused, not a read or a move: {line}")
        return self._send(line, wait, until)

    def _send(self, line, wait, until=None):
        self.port.reset_input_buffer()
        self.port.write((line + "\n").encode())
        end, reply = time.monotonic() + wait, b""
        while time.monotonic() < end:
            reply += self.port.read(self.port.in_waiting or 1)
            if until and until(reply.decode("utf-8", "replace")):
                break
        return reply.decode("utf-8", "replace")

    def move(self, address, command):
        self.ask(f"{address} {command}", 0.02)

    def stop(self):
        self.ask("x")

    def status(self, address):
        for _ in range(4):
            status = parse_status(self.ask(f"{address} s", 0.4, lambda text: parse_status(text, address)), address)
            if status:
                return status
        raise BoardError(f"module {address} doesn't answer")

    def uid(self, address, missing=BoardError):
        """The module's hardware ID. With missing=None, None when nobody answers at the address."""

        def answer(text):
            return next((m for m in PING.finditer(text) if int(m[1]) == address), None)

        for _ in range(3):
            found = answer(self.ask(f"{address} ping", 1, answer))
            if found and found[2]:
                return found[2]
            if found and missing is None:  # the controller has asked several times itself
                return None
        raise BoardError(f"module {address} doesn't answer")

    def all_settings(self, address):
        """Every setting the module has, as {name: number}."""
        for _ in range(3):
            found = {key: int(value) for key, value in SETTING.findall(self.ask(f"{address} cfg", 0.6))}
            if {"cpr", "flaps", "foff", "lead"} <= found.keys():
                return found
        raise BoardError(f"module {address} didn't send its settings")

    def save_setting(self, address, name, value):
        """Save one setting and read it back."""
        if not self.may_save or name not in SAVED:
            raise ValueError(f"refused to save {name}")
        done = f"[{int(address)}] saved"
        for _ in range(3):
            reply = self._send(f"{int(address)} set {name} {int(value)}", 1, lambda text: done in text)
            if done in reply and self.all_settings(address)[name] == value:
                return
        raise BoardError(f"module {address} didn't save {name}")

    def settings(self, address):
        found = self.all_settings(address)
        return Settings(found["cpr"], found["flaps"], found["foff"])
