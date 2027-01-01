"""Turn every drum once and watch where each flap falls. Saves nothing."""

from dataclasses import dataclass, field

import numpy as np

from ..analysis import locate, soft_gray
from ..board import BoardError
from ..measure import silent
from .board import Status
from .drum import Unclear, changed, contrasts, find_blank, middles, read_drum
from .letters import find_faults, recognize

NUDGES = 6  # for each flap: more place it more finely, but take longer
AROUND = 0.15  # of the box: this much more on every side is kept for recognizing the letters
TOO_BIG = 2  # times the usual size: more than one module changed. On a real display the largest was 1.2 times the usual


@dataclass
class Module:
    number: int
    status: Status
    box: tuple | None = None
    starts: np.ndarray | None = None  # where each letter starts to show, steps after the magnet
    turn: int = 0  # steps in a real turn of this motor
    photos: list = field(default_factory=list)  # each letter as it looked half way between two drops
    recognized: bool = False  # these are the default flaps, so each one was checked
    faults: list = field(default_factory=list)  # printed flaps that aren't right
    unchecked: list = field(default_factory=list)  # letters that the default flaps don't have
    problem: str | None = None

    @property
    def middles(self):
        """Where the module should stop for each letter."""
        return middles(self.starts, self.turn)

    @property
    def early(self):
        """How many flaps before the middle it stops now, for each letter."""
        away = self.middles - np.array(self.status.stops)
        return ((away + self.turn / 2) % self.turn - self.turn / 2) * len(self.starts) / self.turn

    @property
    def wrong(self):
        """The numbers of the letters for which it now shows another one."""
        long = (np.roll(self.starts, -1) - self.starts) % self.turn
        return [i for i, stop in enumerate(self.status.stops) if (stop - self.starts[i]) % self.turn >= long[i]]


def around(a, b):
    """The box round two boxes. Either can be None."""
    if a is None or b is None:
        return a or b
    x, y = min(a[0], b[0]), min(a[1], b[1])
    return x, y, max(a[0] + a[2], b[0] + b[2]) - x, max(a[1] + a[3], b[1] + b[3]) - y


def find_modules(board, camera, modules, say=silent):
    """Turn one module at a time: what changes in the picture is that module."""
    before = camera.picture()

    def find(module):
        nonlocal before
        say(f"Finding module {module.number}")
        module.box = None
        for _ in range(2):  # a letter can be much narrower than the next
            board.jog({module.number: round(1.5 * module.status.steps / len(module.status.stops))})
            after = camera.picture()
            module.box = around(module.box, locate(before, after))
            before = after

    def too_big():
        """All modules are the same size. A larger box also has something else in it, such as a light or a person."""
        sizes = np.sort([m.box[2:] for m in modules if m.box], axis=0)
        usual = sizes[(len(sizes) - 1) // 2] if len(sizes) else None  # the median. Of two, the smaller one
        return [m for m in modules if m.box and any(np.array(m.box[2:]) > TOO_BIG * usual)]

    for module in modules:
        find(module)
    for module in too_big():
        find(module)
    for module in too_big():
        module.problem = "something else changed in the picture while it was being found: measure again"
    for module in modules:
        if module.box is None:
            module.problem = "not found in the picture"


def crop(picture, box):
    x, y, width, height = box
    return soft_gray(picture[y : y + height, x : x + width])


def widen(box):
    """The box with some more around it, and where the box itself is in there."""
    x, y, width, height = box
    beside, above = round(AROUND * width), round(AROUND * height)
    left, top = max(0, x - beside), max(0, y - above)
    return (left, top, x + width + beside - left, y + height + above - top), (x - left, y - top, width, height)


def read_letters(module, seen, letters):
    """Take the drum apart into its letters, and check every flap if they are the default ones.

    seen: the changes, places and pictures of a turn, with pictures of the widened box.
    """
    place, (_, inner) = None, widen(module.box)

    def inside(picture):
        x, y, width, height = inner
        return picture[y : y + height, x : x + width]

    def first(pictures):
        nonlocal place
        place = recognize(pictures, letters, inner)
        if place:  # all the letters together say it better than the blank one alone, which can have a reflection
            return -place.ahead % len(letters)
        return find_blank(contrasts([inside(picture) for picture in pictures]))

    module.starts, pictures = read_drum(*seen, module.turn, len(letters), first)
    module.photos = [inside(picture) for picture in pictures]
    if place:
        module.recognized, module.faults = True, find_faults(pictures, place)
        module.unchecked = [flap.label for flap in place.drum.flaps if not flap.prints]


def watch_turn(board, camera, modules, say=silent, again=""):
    """One turn in small nudges, all modules together, with a picture after each. Starts at the magnets.

    Gives the modules whose pictures were unclear. Another turn may show them better.
    """
    count = len(modules[0].status.stops)
    nudge = max(round(modules[0].status.steps / count / NUDGES), 1)
    seen = {m.number: ([], [], []) for m in modules}  # changes, (from, to), pictures
    at, turning = {m.number: 0 for m in modules}, {m.number: m for m in modules}
    first, unclear = camera.picture(), []
    before = {m.number: crop(first, m.box) for m in modules}
    for done in range(round(1.2 * count * NUDGES)):
        if not turning:
            break
        say(f"Watching the flaps fall{again}: {min(99, round(100 * done / count / NUDGES))}%")
        board.jog(dict.fromkeys(turning, nudge))
        after = camera.picture()
        for status in board.modules():
            if module := turning.get(status.number):
                changes, places, pictures = seen[module.number]
                now = crop(after, module.box)
                pictures.append(crop(after, widen(module.box)[0]))
                changes.append(changed(before[module.number], now))
                places.append((at[module.number], status.position))
                before[module.number] = now
                if status.position < at[module.number]:  # past the magnet: that was the whole turn
                    module.turn = status.turn
                    del turning[module.number]
                at[module.number] = status.position
    for module in modules:
        if module.number in turning:
            module.problem = "its magnet didn't come by in a whole turn"
        elif abs(module.turn / module.status.steps - 1) > 0.05:
            module.problem = f"a turn took {module.turn} steps instead of about {module.status.steps}"
        else:
            say(f"Reading the drum of module {module.number}")
            try:
                read_letters(module, seen[module.number], board.letters)
            except Unclear as why:
                module.problem = str(why)
                unclear.append(module)
    return unclear


def check_magnets(board, modules):
    lost = {status.number: status.lost for status in board.modules()}
    for module in modules:
        if lost[module.number] > module.status.lost and not module.problem:
            module.problem = "its magnet wasn't where it should be: something may be stuck or slipping"


def measure(board, camera, numbers, say=silent):
    known = {status.number: status for status in board.modules()}
    if unknown := [n for n in numbers if n not in known]:
        raise BoardError(f"there is no module {unknown[0]}: this display has {len(known)}")
    modules = [Module(n, known[n]) for n in numbers]
    for module in modules:
        if not module.status.enabled:
            module.problem = "switched off in the display"

    def usable():
        return [m for m in modules if not m.problem]

    if usable():
        say("Homing")
        board.home()
        find_modules(board, camera, usable(), say)
    if usable():
        say("Homing")
        board.home()  # so that every module starts its turn at its magnet
        unclear = watch_turn(board, camera, usable(), say)
        for module in unclear:
            module.problem = None
        check_magnets(board, modules)
        if again := [m for m in unclear if not m.problem]:  # a light or a person may have been in the way
            say("Homing")
            board.home()
            watch_turn(board, camera, again, say, " again")
    check_magnets(board, modules)
    return modules
