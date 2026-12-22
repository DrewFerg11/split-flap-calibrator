"""Find every module in the picture and measure how far each stops from the middle of its flap. Saves no setting."""

import time
from dataclasses import dataclass, field

from .analysis import Offset, change, combine, find_spot, locate
from .board import BoardError

SPOTS = (10, 24, 38)  # spread round the drum: one spot can be 0.1 flap off the drum's average
STEP = 20  # counts a nudge, about a tenth of a flap


@dataclass
class Module:
    address: int
    settings: object
    box: tuple | None = None
    spots: list = field(default_factory=list)
    problem: str | None = None

    @property
    def offset(self) -> Offset | None:
        return combine(self.spots) if self.spots and not self.problem else None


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


def find_modules(board, camera, modules, flap):
    """Move one module at a time by one flap: what changes in the picture is that module."""
    addresses = [m.address for m in modules]
    for address in addresses:
        board.move(address, f"f {flap}")
    wait_idle(board, addresses)
    before = camera.picture()
    for module in modules:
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
    before = camera.picture()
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
        before = after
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
        else:
            module.problem = f"no clean pair of drops near flap {flap}"


def measure(board, camera, addresses, spots=SPOTS, step=STEP):
    modules = [Module(a, board.settings(a)) for a in addresses]
    for address in addresses:
        board.move(address, "home")
    wait_idle(board, addresses)
    find_modules(board, camera, modules, spots[0] - 3)
    for flap in spots:
        if usable := [m for m in modules if not m.problem]:
            measure_spot(board, camera, usable, flap, step)
    return modules
