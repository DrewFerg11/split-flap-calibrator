"""The sfcal commands for a Split-Flap-Display."""

import sys
from pathlib import Path

import numpy as np

from ..board import BoardError
from ..offsets import BackupError
from .board import DisplayBoard
from .calibrate import IN_THE_MIDDLE, RESTORED, SAVED, calibrate, read_backup, show_all, undo
from .measure import measure

NAMED = 8  # wrong letters are listed up to this many
MIXED_UP = "The letters are still mixed up from this: send the display a text to clear them."


def names(letters):
    listed = " ".join("blank" if letter == " " else letter for letter in letters[:NAMED])
    return listed + (f" and {len(letters) - NAMED} more" if len(letters) > NAMED else "")


def report(modules, letters, seen=None):
    """seen: after a check, {module: [the letters that didn't show]}."""
    print("module  wrong now  stops early by  uneven by   result")
    for m in modules:
        if m.problem:
            print(f"{m.number:>6}  {'':>9}  {'':>14}  {'':>9}   {m.problem}")
            continue
        usual = float(np.median(m.early))
        uneven = float(np.abs(m.early - usual).max())
        wrong = [letters[i] for i in m.wrong] if seen is None else seen[m.number]
        result = f"wrong: {names(wrong)}" if wrong else "every flap in its place"
        print(f"{m.number:>6}  {len(wrong):>9}  {usual:>+9.2f} flap  {uneven:>4.2f} flap   {result}")


def report_flaps(modules):
    """What is printed on the flaps, against the default ones."""
    measured = [m for m in modules if not m.problem]
    for m in measured:
        for fault in m.faults:
            print(f"module {m.number}, flap {fault.name}: {fault.problem}")
    if recognized := [m for m in measured if m.recognized]:
        right = sum(not m.faults for m in recognized)
        print(f"Compared with the default flaps: {right} of {len(recognized)} modules have every flap right.")
        if recognized[0].unchecked:
            print(f"The default flaps don't have these, so they weren't compared: {' '.join(recognized[0].unchecked)}")
    if other := [str(m.number) for m in measured if not m.recognized]:
        print(f"Not the default flaps, so the letters weren't compared: module {', '.join(other)}")


def report_changes(modules, changes, left):
    print("module  wrong before  result")
    changed = {c.number: c for c in changes}
    for m in modules:
        before = "" if m.problem else len(m.wrong)
        if c := changed.get(m.number):
            result = f"{c.result} (wrong: {names(c.wrong)})" if c.wrong else c.result
        else:
            result = f"not changed: {left[m.number]}"
        print(f"{m.number:>6}  {before:>12}  {result}")


def run(command, board, camera, numbers, folder):
    """Do what a command asks and print the result. Gives the exit code: 0 when every module is fine."""
    if command == "calibrate":
        modules, changes, left, _ = calibrate(board, camera, numbers, folder)
        report_changes(modules, changes, left)
        report_flaps(modules)
        print(MIXED_UP)
        fine = all(c.result == SAVED for c in changes) and all(why == IN_THE_MIDDLE for why in left.values())
        return 0 if fine and not any(m.faults for m in modules) else 1
    modules = measure(board, camera, numbers)
    measured = [m for m in modules if not m.problem]
    report(modules, board.letters, show_all(board, camera, measured) if command == "check" and measured else None)
    report_flaps(modules)
    print(f"No settings were saved. {MIXED_UP}")
    return 0 if len(measured) == len(modules) else 1


def main(options, refuse):
    """The command for a display at an address. refuse: how a wrong command line is answered."""
    from ..camera import Camera, CameraError

    if options.command == "undo":
        file = options.file or max(Path(options.backup).glob("stops-*.json"), default=None)
        if file is None:
            refuse(f"there are no old stops in {options.backup}")
        try:
            read_backup(file)
        except (BackupError, OSError) as error:
            refuse(str(error))
    elif options.flaps or options.outlines:
        refuse("a Split-Flap-Display needs no --flaps or --outlines: the order of its letters is always the same")
    try:
        board = DisplayBoard(options.port, may_save=options.command in ("calibrate", "undo"))
        if options.command == "undo":
            results = undo(board, file)
            for number, result in results:
                print(f"module {number}: {result}")
            return 0 if all(result.startswith(RESTORED) for _, result in results) else 1
        camera = Camera(options.camera, exposure=options.exposure)
        try:
            return run(options.command, board, camera, options.modules, getattr(options, "backup", None))
        finally:
            camera.close()
    except (BoardError, CameraError, OSError) as error:  # OSError: the folder for the old stops
        print(f"Stopped: {error}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Stopped", file=sys.stderr)
    return 1
