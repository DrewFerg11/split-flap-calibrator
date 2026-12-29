"""Save a stop for every letter, prove it with pictures, and undo it. The old settings go to a file first."""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..board import BoardError
from ..measure import silent
from ..offsets import BackupError
from .drum import changed
from .measure import crop, measure

FINE = 0.15  # flaps: stops this close to the middle are left as they are. Measuring is only this good to about 0.1
SAME_TURN = 3  # steps between two measured turns of the same motor
IN_THE_MIDDLE = "already in the middle of every flap"
SAVED = "saved"
RESTORED = ("old stops back", "already has")  # how undo's answer starts when a module has its old stops


@dataclass
class Change:
    number: int
    old: dict  # as the firmware keeps it: {"stepsPerRot": …, "flaps": […]}
    new: dict
    wrong: list = field(default_factory=list)  # letters that didn't show at their new stop
    result: str = "not saved"


def plan(board, modules):
    """The stops to change, and {module: why not} for the others. Unclear means no change."""
    changes, left = [], {}
    for m in modules:
        if m.problem:
            left[m.number] = m.problem
        elif np.abs(m.early).max() < FINE:
            left[m.number] = IN_THE_MIDDLE
        else:
            steps = m.status.steps if abs(m.turn - m.status.steps) <= SAME_TURN else m.turn
            # The firmware takes a module's offset off a saved stop.
            flaps = [(round(middle) + m.status.offset) % steps for middle in m.middles]
            changes.append(Change(m.number, board.calibration(m.number), {"stepsPerRot": steps, "flaps": flaps}))
    return changes, left


def back_up(changes, folder):
    """Write the old and the new stops to a new file, before anything is saved."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / time.strftime("stops-%Y%m%d-%H%M%S.json")
    modules = [{"module": c.number, "old": c.old, "new": c.new} for c in changes]
    with file.open("x", encoding="utf-8") as out:
        json.dump({"schema": 1, "display": "Split-Flap-Display", "modules": modules}, out, indent=1)
    return file


def read_backup(file):
    """[(module, old, new)]."""

    def stops(saved):
        return {"stepsPerRot": int(saved["stepsPerRot"]), "flaps": [int(flap) for flap in saved["flaps"]]}

    try:
        data = json.loads(Path(file).read_text(encoding="utf-8"))
        if data["schema"] != 1 or data["display"] != "Split-Flap-Display":
            raise BackupError(f"{file} isn't for a Split-Flap-Display")
        return [(int(m["module"]), stops(m["old"]), stops(m["new"])) for m in data["modules"]]
    except BackupError:
        raise
    except (KeyError, TypeError, ValueError) as error:  # ValueError: also what json and the decoder raise
        raise BackupError(f"{file} isn't a file with old stops") from error


def shows(seen, i, photos):
    """Whether a picture shows letter i, going by the pictures of all the letters.

    A stop that is off shows a flap close to the right one, so only those are compared with each other: O and 0 can look
    the same. Far from the right one, hardly any letter looks like its own picture.
    """
    away = [changed(photo, seen) for photo in photos]
    close = [away[(i + k) % len(away)] for k in range(-3, 4)]
    return away[i] == min(close) and away[i] < np.median(away) / 2


def show_all(board, camera, modules, say=silent):
    """Go to every letter, and give {module: [the letters that didn't show]}, going by the pictures of measure()."""
    wrong = {m.number: [] for m in modules}
    for i, letter in enumerate(board.letters):
        say(f"Looking at every flap: {i + 1} of {len(board.letters)}")
        now = {status.number: status for status in board.modules()}
        board.jog({n: (now[n].stops[i] - now[n].position) % now[n].steps for n in wrong})
        picture = camera.picture()
        for m in modules:
            seen = crop(picture, m.box)
            if not shows(seen, i, m.photos):
                wrong[m.number].append(letter)
    return wrong


def calibrate(board, camera, numbers, folder, say=print, progress=silent):
    """Measure, save new stops, look at every letter. Stops that don't all show the right one are put back.

    Gives (the modules as measured, the changes, {module: why nothing was changed}, the file with the old stops).
    """
    modules = measure(board, camera, numbers, say=progress)
    changes, left = plan(board, modules)
    if not changes:
        return modules, changes, left, None
    file = back_up(changes, folder)
    say(f"Old stops are in {file}")
    unproven = list(changes)  # from here on they may be saved, even if the answer gets lost
    try:
        progress("Saving new stops")
        board.save({c.number: c.new for c in changes})
        measured = {m.number: m for m in modules}
        wrong = show_all(
            board, camera, [measured[c.number] for c in changes], lambda text: progress(f"Proving: {text}")
        )
        for change in changes:
            change.wrong = wrong[change.number]
            if not change.wrong:
                change.result = SAVED
                unproven.remove(change)
    finally:  # also when the camera or the network fails half way
        if unproven:
            try:
                board.save({c.number: c.old for c in unproven})
                result = "put back: not every letter was right"
            except (BoardError, OSError) as error:
                result = f"NOT PUT BACK ({error}): run sfcal undo"
            for change in unproven:
                change.result = result
                say(f"module {change.number}: {result}")
    return modules, changes, left, file


def undo(board, file):
    """Put the old stops of a file back. Gives [(module, what happened)]. Stops changed since then are left alone."""
    known, back, results = {status.number for status in board.modules()}, {}, []
    for number, old, new in read_backup(file):
        now = board.calibration(number) if number in known else None
        if now is None:
            results.append((number, "not on the display"))
        elif now == old:
            results.append((number, "already has its old stops"))
        elif now != new:
            results.append((number, "left alone: its stops were changed since"))
        else:
            back[number] = old
            results.append((number, "old stops back"))
    if back:
        board.save(back)
    return results
