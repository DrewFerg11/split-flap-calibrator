"""The controller's USB console, limited to commands that read or move. Nothing here can save a setting."""

import re
import time
from dataclasses import dataclass

ALLOWED = re.compile(r"^(x|(\d+ )?(s|cfg|home|f \d+|go \d+))$")
# "duty" follows the count, so matching it proves the whole number has arrived.
STATUS = re.compile(r"\[(\d+)\] (\w+)\s+(?:flap\s+([\d.]+)|not homed)\s+count\s+(-?\d+)\s+duty")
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
    def __init__(self, port):
        import serial

        self.port = serial.Serial()
        self.port.port, self.port.baudrate, self.port.timeout = port, 115200, 0.05
        self.port.dtr = self.port.rts = False  # opening the port must not reset the controller
        self.port.open()

    def close(self):
        self.port.close()

    def ask(self, line, wait=0.25, until=None):
        if not ALLOWED.match(line):
            raise ValueError(f"refused, not a read or a move: {line}")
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

    def settings(self, address):
        found = {key: int(value) for key, value in SETTING.findall(self.ask(f"{address} cfg", 0.6))}
        if not {"cpr", "flaps", "foff"} <= found.keys():
            raise BoardError(f"module {address} didn't send its settings")
        return Settings(found["cpr"], found["flaps"], found["foff"])
