"""One run at a time, in the background, for the web page: what it is doing, the picture it waits for, its result."""

import threading
import time
from contextlib import contextmanager

import cv2
import numpy as np

from .artwork import HALF
from .board import BoardError
from .camera import CameraError
from .check import check
from .faults import NOT_CHECKED
from .measure import measure
from .offsets import calibrate

COMMANDS = ("measure", "check", "calibrate")


class Stopped(RuntimeError):
    """Someone pressed Stop."""


class Runner:
    """Also the camera of the run: it asks the page for a picture and waits until that arrives."""

    def __init__(self, patience=15):
        self.patience = patience  # seconds to wait for a picture from the page
        self.news = threading.Condition()
        self.version = 0
        self.thread = None
        self.stopping = False
        self.arrived = None
        self.asked = 0  # numbers the pictures asked for, on through all runs: a late one never fits a newer run
        self.state = {"running": False, "owner": None, "doing": "", "pictures": 0, "wanted": None}
        self.state |= {"result": None, "error": None}

    def _tell(self, **changes):
        with self.news:
            self.state |= changes
            self.version += 1
            self.news.notify_all()

    def look(self, seen=None, wait=20):
        """(version, state), as soon as there is something newer than version `seen`."""
        with self.news:
            if seen is not None:
                self.news.wait_for(lambda: self.version != seen, wait)
            return self.version, dict(self.state)

    def _claim(self, doing, owner=None):
        """From here on nothing else can start, until `running` is False again."""
        with self.news:
            if self.state["running"]:
                raise ValueError("the display is busy: wait until it is done, or stop it")
            self.stopping, self.arrived = False, None
            self._tell(running=True, owner=owner, doing=doing, pictures=0, wanted=None, result=None, error=None)

    @contextmanager
    def alone(self, doing):
        """For work outside a run that a run must not mix with."""
        self._claim(doing)
        try:
            yield
        finally:
            self._tell(running=False, doing="")

    def start(self, command, owner, open_board, addresses, drums, folder):
        """owner: the page that sends the pictures. open_board: called in the background, gives the board."""
        if command not in COMMANDS or not addresses:
            raise ValueError("nothing to do")
        self._claim("Connecting", owner)
        work = (command, open_board, addresses, drums, folder)
        self.thread = threading.Thread(target=self._run, args=work, daemon=True)
        self.thread.start()

    def stop(self):
        with self.news:
            self.stopping = True
            self.news.notify_all()

    def finish(self, patience=60):
        """Before the program ends: stop the run and wait until it has put unproven offsets back."""
        self.stop()
        with self.news:
            self.news.wait_for(lambda: not self.state["running"], patience)

    def _run(self, command, open_board, addresses, drums, folder):
        result = error = None
        try:
            board = open_board()
            try:
                result = self._work(command, board, addresses, drums, folder)
            except Exception:
                board.stop()
                raise
            finally:
                board.close()
        except Stopped:
            error = "Stopped. Offsets that weren't proven yet were put back." if command == "calibrate" else "Stopped."
        except (BoardError, CameraError, OSError) as problem:
            error = str(problem)
        except Exception as problem:  # the page must never show a run that isn't there any more
            error = f"Something went wrong in the calibrator: {type(problem).__name__}: {problem}"
        self._tell(running=False, doing="", wanted=None, result=result, error=error)

    def _work(self, command, board, addresses, drums, folder):
        def doing(text):
            self._tell(doing=text)

        if command == "calibrate":
            modules, changes, left, file = calibrate(board, self, addresses, drums, folder, doing, doing)
            return {"command": command, "backup": file and file.name} | summary(modules, bool(drums), changes, left)
        modules = measure(board, self, addresses, drums=drums, say=doing)
        if command == "check":
            check(board, self, modules, doing)
        return {"command": command} | summary(modules, bool(drums))

    def picture(self):
        with self.news:
            self.asked = number = self.asked + 1
            self._tell(wanted=number)
            end = time.monotonic() + self.patience
            while self.arrived is None or self.arrived[0] != number:
                if self.stopping:
                    raise Stopped
                if not self.news.wait(end - time.monotonic()) and time.monotonic() > end:
                    raise CameraError("no pictures from the page: keep it open and in front of other windows")
            picture = self.arrived[1]
            self._tell(wanted=None, pictures=self.state["pictures"] + 1)
        if self.stopping:
            raise Stopped
        return picture

    def deliver(self, owner, number, data):
        """A picture from the page, as a JPEG file. False when nobody waits for it."""

        def late():
            return owner != self.state["owner"] or number != self.state["wanted"]

        with self.news:
            if late():
                return False
        picture = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if picture is None:
            raise ValueError("that isn't a picture")
        with self.news:
            if late():  # decoding takes a moment
                return False
            self.arrived = (number, picture)
            self.news.notify_all()
        return True


def frame(module):
    """Where the page draws a module's box: round its flap once that is recognized, else round what changed."""
    if module.box is None or module.early is None:
        return module.box
    x, y, _, height = module.box
    view, drum = module.place.view, module.place.drum
    left, top = max(0, x - 3 * height), max(0, y - height)  # view counts from here, see measure.surroundings
    wide, high = drum.width * view.scale, 2 * HALF * view.scale
    return [round(v) for v in (left + view.x - wide / 2, top + view.y - high / 2, wide, high)]


def summary(modules, flaps_known, changes=(), left=None):
    """What the page shows about a run."""
    changed = {c.address: c for c in changes}
    rows = []
    for m in modules:
        row = {"address": m.address, "box": frame(m), "problem": m.problem, "checked": m.checked, "faults": []}
        row["early"] = m.early if flaps_known else m.offset and m.offset.early
        row["recognized"] = m.early is not None
        row["drum"] = m.place.drum.name if row["recognized"] else None
        for fault in m.faults:
            name = m.place.drum.flaps[fault.flap].label
            kind = "unknown" if fault.problem == NOT_CHECKED else "fault"
            row["faults"].append(
                {"flap": fault.flap, "name": name, "half": fault.half, "problem": fault.problem, "kind": kind}
            )
        if c := changed.get(m.address):
            row["change"] = {
                "old": c.old,
                "new": c.new,
                "after": c.after,
                "saved": c.result == "saved",
                "text": c.result,
            }
        elif left:
            row["left"] = left.get(m.address)
        rows.append(row)
    return {"flaps_known": flaps_known, "modules": rows}
