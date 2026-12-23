"""Find every module in the picture and measure how far each stops from the middle of its flap. Saves no setting."""

import time
from dataclasses import dataclass, field

from .analysis import Offset, change, combine, find_spot, locate, steady_pictures
from .board import BoardError
from .faults import find_faults
from .match import Place, brightness, find_place, fitting, guess_view

SPOTS = (10, 24, 38)  # spread round the drum: one spot can be 0.1 flap off the drum's average
STEP = 20  # counts a nudge, about a tenth of a flap


@dataclass
class Module:
    address: int
    settings: object
    box: tuple | None = None
    spots: list = field(default_factory=list)
    photos: list = field(default_factory=list)  # (the flap number reported at that stop, the picture around the module)
    place: Place | None = None  # what the pictures show, when there is a flap list
    faults: list = field(default_factory=list)  # flaps that don't look right
    checked: int = 0  # how many of its flaps were looked at, after a full check
    problem: str | None = None

    @property
    def offset(self) -> Offset | None:
        """The part of a flap."""
        return combine(self.spots) if self.spots and not self.problem else None

    @property
    def early(self) -> float | None:
        """How many flaps the module stops early, whole ones included. None unless the flaps were recognized."""
        if self.offset is None or self.place is None or not self.place.clear:
            return None
        flaps = self.settings.flaps
        return self.offset.early - ((self.place.ahead + flaps // 2) % flaps - flaps // 2)


def surroundings(box, picture):
    """The part of a picture with a module and enough around it: a word may be much shorter than its flap."""
    x, y, width, height = box
    return picture[max(0, y - height) : y + 2 * height, max(0, x - 3 * height) : x + width + 3 * height].copy()


def inside(box):
    """Where the box is in its surroundings."""
    x, y, width, height = box
    return min(x, 3 * height), min(y, height), width, height


def wait_idle(board, addresses, limit=30):
    """The last status of each module once all have stopped."""
    stopped, end = {}, time.monotonic() + limit
    while len(stopped) < len(addresses):
        if time.monotonic() > end:
            board.stop()
            raise BoardError("modules kept moving, so they were told to stop")
        for address in addresses:
            if address not in stopped and (status := board.status(address)).idle:
                stopped[address] = status
    return stopped


def silent(text):
    """Where progress goes when nobody wants to see it."""


def find_modules(board, camera, modules, flap, say=silent):
    """Move one module at a time by one flap: what changes in the picture is that module."""
    addresses = [m.address for m in modules]
    for address in addresses:
        board.move(address, f"f {flap}")
    wait_idle(board, addresses)
    before = camera.picture()
    for module in modules:
        say(f"Finding module {module.address}")
        board.move(module.address, f"f {flap + 1}")
        wait_idle(board, [module.address])
        after = camera.picture()
        module.box = locate(before, after)
        before = after
        if module.box is None:
            module.problem = "not found in the picture"


def measure_spot(board, camera, modules, flap, step=STEP):
    """Nudge all the modules past two drops, taking a picture after each nudge."""
    addresses = [m.address for m in modules]
    for address in addresses:
        board.move(address, f"f {flap - 1}")
    counts = {a: [s.count] for a, s in wait_idle(board, addresses).items()}
    changes = {a: [] for a in addresses}
    pictures = [before := camera.picture()]
    needed = {m.address: 2.6 * m.settings.counts_per_flap for m in modules}
    # A nudge shorter than a module's learned brake lead doesn't move it, so go by the counts, not by nudges sent.
    for _ in range(int(2 * max(needed.values()) / step)):
        moving = [a for a in addresses if counts[a][-1] - counts[a][0] < needed[a]]
        if not moving:
            break
        for address in moving:
            board.move(address, f"go {step}")
        for address, status in wait_idle(board, addresses).items():
            counts[address].append(status.count)
        after = camera.picture()
        for module in modules:
            changes[module.address].append(change(before, after, module.box))
        pictures.append(before := after)
    for module in modules:
        last, per_flap = board.status(module.address), module.settings.counts_per_flap
        spot = find_spot(
            changes[module.address],
            counts[module.address],
            lambda count, last=last, per=per_flap, flaps=module.settings.flaps: (
                (last.flap - (last.count - count) / per) % flaps
            ),
            per_flap,
        )
        if spot:
            module.spots.append(spot)
            for i, reads in steady_pictures(spot, counts[module.address], per_flap):
                module.photos.append((reads, surroundings(module.box, pictures[i])))
        else:
            module.problem = f"no clean pair of drops near flap {flap}"


def recognize(module, drums):
    """Compare a measured module's pictures with the flap list, to find out which flaps they show."""
    drums = [drum for drum in fitting(drums, module.box) if len(drum.flaps) == module.settings.flaps]
    if not drums or not module.photos:
        return
    part = module.offset.early
    flaps = [round(reads - part) % module.settings.flaps for reads, _ in module.photos]
    photos = [brightness(photo) for _, photo in module.photos]
    module.place = find_place(photos, flaps, drums, guess_view(inside(module.box)))
    if module.place and module.place.clear:
        module.faults = find_faults(photos, flaps, module.place)


def measure(board, camera, addresses, spots=SPOTS, step=STEP, drums=(), say=silent):
    """drums: the app's flap list (artwork.load_drums). Without it only the part of a flap is known."""
    modules = [Module(a, board.settings(a)) for a in addresses]
    say("Homing")
    for address in addresses:
        board.move(address, "home")
    wait_idle(board, addresses)
    find_modules(board, camera, modules, spots[0] - 3, say)
    for flap in spots:
        if usable := [m for m in modules if not m.problem]:
            say(f"Watching flaps fall near flap {flap}")
            measure_spot(board, camera, usable, flap, step)
    for module in modules:
        if module.offset:
            say(f"Recognizing the flaps of module {module.address}")
            recognize(module, drums)
    return modules
