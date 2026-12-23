"""Save new offsets, prove them with a second measurement, and undo them. The old settings go to a file first."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from .analysis import new_foff
from .board import BoardError
from .measure import measure, silent

FINE = 0.05  # flaps off the middle that are not worth a new setting
SPREAD = 0.3  # flaps the places round the drum may differ: a healthy drum had 0.23
IN_THE_MIDDLE = "already in the middle"
RESTORED = ("offset back", "already at")  # how undo's answer starts when a module has its old offset
PROVEN = 0.15  # flaps off the middle that a new offset may leave


class BackupError(ValueError):
    """The file with old settings can't be used."""


@dataclass
class Change:
    """The new offset for one module, and what became of it."""

    address: int
    uid: str
    before: float  # flaps the module stopped early
    old: int
    new: int
    after: float | None = None
    result: str = "not saved"


def plan(modules, uids):
    """The offsets to change, and {address: why not} for the other modules. Unclear means no change.

    uids: {address: hardware ID} from before the measurement.
    """
    changes, left = [], {}
    for m in modules:
        if m.problem or m.offset is None:
            left[m.address] = m.problem or "not measured"
        elif m.early is None:
            left[m.address] = "flaps not recognized"
        elif m.offset.spread > SPREAD:
            left[m.address] = f"its places round the drum differ by {m.offset.spread:.2f} flap"
        elif abs(m.early) < FINE:
            left[m.address] = IN_THE_MIDDLE
        else:
            old = m.settings.foff
            new = new_foff(old, m.early, m.settings.counts_per_flap)
            changes.append(Change(m.address, uids[m.address], m.early, old, new))
    return changes, left


def back_up(board, uids, changes, folder):
    """Write every setting of these modules to a new file, before anything is saved. uids: see plan."""
    new = {change.address: change.new for change in changes}
    modules = []
    for address, uid in uids.items():
        settings = board.all_settings(address)
        check_uid(board, address, uid)  # after reading them, so these settings belong to this module
        modules.append({"address": address, "uid": uid, "settings": settings, "new_foff": new.get(address)})
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / time.strftime("offsets-%Y%m%d-%H%M%S.json")
    with file.open("x", encoding="utf-8") as out:
        json.dump({"schema": 1, "modules": modules}, out, indent=1)
    return file


def read_backup(file):
    """[(uid, address then, old foff, new foff)] of the modules that were changed."""
    try:
        data = json.loads(Path(file).read_text(encoding="utf-8"))
        if data["schema"] != 1:
            raise BackupError(f"{file} has schema {data['schema']}, not 1")
        return [
            (str(m["uid"]), int(m["address"]), int(m["settings"]["foff"]), int(m["new_foff"]))
            for m in data["modules"]
            if m["new_foff"] is not None
        ]
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, BackupError):
            raise
        raise BackupError(f"{file} isn't a file with old settings") from error


def check_uid(board, address, uid):
    if board.uid(address) != uid:
        raise BoardError(f"module {address} is not the module it was: addresses have changed")


def write(board, address, uid, foff, lead=None):
    """Save an offset, and the brake lead as it was: nudges change what a module has learned, and any save stores it."""
    check_uid(board, address, uid)
    if lead is not None:
        board.save_setting(address, "lead", lead)
    board.save_setting(address, "foff", foff)


def calibrate(board, camera, addresses, drums, folder, say=print, progress=silent):
    """Measure, save new offsets, measure again. An offset that the second measurement doesn't prove is put back.

    Gives (the modules as first measured, the changes, {address: why nothing was changed}, the file with old settings).
    """
    uids = {a: board.uid(a) for a in addresses}
    leads = {a: board.all_settings(a)["lead"] for a in addresses}
    modules = measure(board, camera, addresses, drums=drums, say=progress)
    changes, left = plan(modules, uids)
    if not changes:
        return modules, changes, left, None
    file = back_up(board, uids, changes, folder)
    say(f"Old settings are in {file}")
    unproven = []
    progress("Saving new offsets")
    try:
        for change in changes:
            check_uid(board, change.address, change.uid)
            unproven.append(change)  # from here on it may be saved, even if the answer gets lost
            write(board, change.address, change.uid, change.new, leads[change.address])
        measured = measure(
            board, camera, [c.address for c in changes], drums=drums, say=lambda text: progress(f"Proving: {text}")
        )
        proof = {m.address: m for m in measured}
        for change in changes:
            change.after = proof[change.address].early
            if change.after is not None and abs(change.after) <= PROVEN:
                write(board, change.address, change.uid, change.new, leads[change.address])
                change.result = "saved"
                unproven.remove(change)
    finally:  # also when the camera or the cable fails half way
        for change in unproven:
            try:
                write(board, change.address, change.uid, change.old, leads[change.address])
                change.result = "put back: the second measurement didn't confirm it"
                say(f"module {change.address}: offset put back to {change.old}")
            except (BoardError, OSError) as error:
                change.result = f"NOT PUT BACK ({error}): run sfcal undo"
                say(f"module {change.address}: {change.result}")
    return modules, changes, left, file


def undo(board, file, addresses=range(1, 64)):
    """Put the old offsets of a file back. Gives [(address or None, uid, what happened)].

    Modules are found by their hardware ID, since addresses can change. An offset changed since then is left alone.
    """
    wanted, results = read_backup(file), []
    places = {}
    for address in dict.fromkeys([*(address for _, address, _, _ in wanted), *addresses]):
        if len(places) == len(wanted):
            break
        uid = board.uid(address, missing=None)
        if uid in {w[0] for w in wanted}:
            places[uid] = address
    for uid, _, old, new in wanted:
        address = places.get(uid)
        if address is None:
            results.append((None, uid, "not on the display"))
            continue
        now = board.all_settings(address)["foff"]
        if now == old:
            results.append((address, uid, f"already at {old}"))
        elif now != new:
            results.append((address, uid, f"left alone: its offset was changed to {now} since"))
        else:
            write(board, address, uid, old)
            results.append((address, uid, f"offset back from {new} to {old}"))
    return results
