"""A Split-Flap-Display's web API. Every position here is in motor steps after the module's magnet."""

import time
from dataclasses import dataclass

from ..board import BoardError
from ..web import Web

LETTERS = {37: " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}  # in the order of the flaps on the drum
LETTERS[48] = LETTERS[37] + "':?!.-/$@#%"
SETTINGS = ("charset", "displayOffset", "magnetPosition", "maxVel", "stepsPerRot", "wireOffsets", "wire1Offsets")


@dataclass(frozen=True)
class Status:
    number: int  # counted from 1: the top row from left to right, then the bottom row
    enabled: bool  # False: the firmware was told never to turn this module
    position: int
    turn: int  # steps between the last two times the magnet came by, 0 before that
    steps: int  # steps the firmware thinks a turn has
    lost: int  # times the magnet wasn't where it should be, or wasn't found
    stops: tuple[int, ...]  # where the module now stops for each letter
    offset: int = 0  # its offset setting: the firmware takes it off a saved stop


class DisplayBoard(Web):
    """Reads and moves a display. Saving needs may_save, see calibrate.py.

    pace: how much faster than a clock the display's time goes, for tests.
    """

    def __init__(self, url, may_save=False, timeout=5, pace=1):
        super().__init__(url, timeout=timeout)
        self.may_save, self.pace = may_save, pace
        status, answer = self._call("GET", "/settings")
        if status != 200:
            raise BoardError(f"the display didn't send its settings (answer {status})")
        # Before v1.5.1 the answer also has the Wi-Fi password in it, so only what is needed is kept.
        settings = {name: answer[name] for name in SETTINGS if name in answer}
        rows = [[int(v) for v in settings[name].split(",") if v] for name in SETTINGS[-2:] if name in settings]
        self.letters = LETTERS.get(int(settings["charset"]), LETTERS[37])
        self.steps, self.speed = int(settings["stepsPerRot"]), min(15.0, float(settings["maxVel"]))
        self.magnet = int(settings["magnetPosition"])
        self.last = self._read()
        magnets = [m["magnetPosition"] for m in self.last["modules"]]
        if magnets != [self.magnet + int(settings["displayOffset"]) + offset for row in rows for offset in row]:
            raise BoardError("restart the display: its hardware settings were changed since it started")
        self.rows = [len(row) for row in rows if row]
        # A run holds out for a minute of bad Wi-Fi: waiting is harmless, the modules stay where they are.
        self.patience, self.tries = 4 * timeout, 12

    def close(self):
        pass

    def stop(self):
        """Nothing to stop: a move is one turn at most, and ends by itself."""

    def _read(self):
        status, answer = self._call("GET", "/calibration")
        if status != 200 or "modules" not in answer:
            raise BoardError(f"the display didn't say where its modules are (answer {status})")
        return answer

    def _steps(self, module):
        return module["stepsPerRot"] or self.steps

    def modules(self):
        """The Status of every module, as it was after the last move."""
        return [self._status(m) for m in self.last["modules"]]

    def _status(self, module):
        steps, magnet, count = self._steps(module), module["magnetPosition"], len(self.letters)
        if len(module["flaps"]) == count:
            places = [self.magnet + flap for flap in module["flaps"]]
        else:  # the firmware spaces the flaps evenly
            places = [int(i * steps / count) for i in range(count)]
        return Status(
            number=module["index"] + 1,
            enabled=module["enabled"],
            position=(module["position"] - magnet) % steps,
            turn=module["lastRevolution"],
            steps=steps,
            lost=module["missedMagnets"] + module["homingFailures"],
            stops=tuple((place - magnet) % steps for place in places),
            offset=magnet - self.magnet,
        )

    def layout(self):
        """[(module, row, column)]."""
        places = [(row + 1, column + 1) for row, count in enumerate(self.rows) for column in range(count)]
        return [(number, *place) for number, place in enumerate(places, 1)]

    def home(self):
        """Turn every module to its magnet."""
        self._move({"action": "home"}, 0)

    def jog(self, steps):
        """Turn modules forward together. steps: {module: how many}, the others stay where they are."""
        wanted = [steps.get(m["index"] + 1, 0) for m in self.last["modules"]]
        self._move({"action": "jog", "steps": wanted}, max(wanted) / self.steps * 60 / self.speed + 0.4)

    def _move(self, command, lasts, limit=40):
        """Do a move and wait until it is done. lasts: seconds it takes at least."""
        before = self.last
        self._do("/calibration/move", command, lasts, limit)
        if self.last["moves"] != before["moves"] + 1:
            raise BoardError(
                "the display also moved by itself: let it show a fixed text first, not a clock, a date or several words"
            )

    def calibration(self, number):
        """What the firmware has saved for a module, as it was after the last command. No flaps: evenly spaced."""
        module = self.last["modules"][number - 1]
        return {"stepsPerRot": module["stepsPerRot"], "flaps": module["flaps"]}

    def save(self, calibrations):
        """Save {module: calibration} and read it back."""
        if not self.may_save:
            raise ValueError("refused to save")
        modules = [{"index": number - 1} | calibration for number, calibration in calibrations.items()]
        self._do("/calibration", {"modules": modules}, 0)
        if any(self.calibration(number) != wanted for number, wanted in calibrations.items()):
            raise BoardError("the display didn't save the new stops")

    def _do(self, path, command, lasts, limit=40):
        """Send a command and wait until it is done. A command is never sent twice."""
        before, lost, end = self.last, None, time.monotonic() + limit
        try:
            # Answer 409 means it is still busy with what an interrupted run asked for, and did nothing: ask again.
            while (reply := self._call("POST", path, command))[0] == 409 and time.monotonic() < end:
                time.sleep(0.1)
        except BoardError as error:
            lost = error  # the display may have got it: its counter tells
        else:
            if reply[0] != 202:
                raise BoardError(f"the display refused: {reply[1].get('message', reply[0])}")
        time.sleep(lasts / self.pace)
        while True:
            now = self._read()
            if now["completed"] < before["completed"]:
                raise BoardError("the display restarted")
            if now["completed"] > before["completed"] and not now["busy"]:
                break
            if lost and not now["busy"]:
                raise lost
            if time.monotonic() > end:
                raise BoardError("the display stayed busy")
            time.sleep(0.05)
        self.last = now
