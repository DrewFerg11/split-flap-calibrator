"""Runs on a Split-Flap-Display for the web page, and what the page shows about them."""

import numpy as np

from .calibrate import IN_THE_MIDDLE, SAVED, calibrate, show_all
from .cli import MIXED_UP, names
from .measure import NUDGES, measure

EDGE = 0.35  # flaps from the middle: from here on a stop is close to showing the next letter


def pictures(command, modules, letters):
    """About how many pictures a run takes: to find the modules, for the turn, and one of every letter."""
    return 2 * modules + 2 + NUDGES * letters + (0 if command == "measure" else letters)


def work(command, board, camera, numbers, folder, say):
    """Do a run. Gives its result for the page."""
    changes, left, file, seen = [], {}, None, {}
    if command == "calibrate":
        modules, changes, left, file = calibrate(board, camera, numbers, folder, say, say)
    else:
        modules = measure(board, camera, numbers, say)
        if command == "check" and (measured := [m for m in modules if not m.problem]):
            seen = show_all(board, camera, measured, say)
    changed = {c.number: c for c in changes}
    rows = []
    for m in modules:
        row = {"address": m.number, "box": m.box, "problem": m.problem, "early": None, "checked": 0, "faults": []}
        row["off"] = ""
        if not m.problem:
            row["early"] = float(np.median(m.early))
            row["off"] = f"{np.abs(m.early).max():.2f} flap"  # one letter that is off is enough to need new stops
            row["checked"] = len(board.letters) if m.number in seen or m.number in changed else 0
        row["verdict"] = verdict(m, board.letters, seen.get(m.number), changed.get(m.number), left.get(m.number))
        rows.append(row)
    result = {"command": command, "flaps_known": True, "note": MIXED_UP, "modules": rows}
    result["off"] = "Was off by up to" if command == "calibrate" else "Off by up to"
    return result | ({"backup": file and file.name} if command == "calibrate" else {})


def verdict(module, letters, seen, change, left):
    """(good, change or bad, the text). seen: the letters that a check found wrong."""
    if module.problem:
        return "bad", capital(module.problem)
    if change:
        if change.result == SAVED:
            return "good", "Adjusted, and every letter is right"
        return "bad", capital(change.result) + (f" (wrong: {names(change.wrong)})" if change.wrong else "")
    if left:
        return ("good", "Already right, so not changed") if left == IN_THE_MIDDLE else ("bad", capital(left))
    wrong = [letters[i] for i in module.wrong] if seen is None else seen
    if wrong:
        return "change", f"{len(wrong)} of {len(letters)} letters wrong: {names(wrong)}. Calibrate it"
    if np.abs(module.early).max() >= EDGE:
        return "change", "Every letter right, but some only just. Calibrate it"
    return "good", "Every letter right"


def capital(text):
    return text[0].upper() + text[1:]
