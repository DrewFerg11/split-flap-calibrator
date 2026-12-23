"""Look at every flap of every module. Saves no setting."""

import math

from .faults import NOT_CHECKED, check_flaps, join_faults
from .match import find_place
from .measure import silent, surroundings, wait_idle

MISSED = 0.3  # flaps a module may stop from where it was sent
LAST = 9  # flaps at the end of the turn that show whether the drum still agrees with its encoder


class Turn:
    """One module's way round its drum, stopping half way between two drops at every flap."""

    def __init__(self, module, status):
        self.module, self.per_flap = module, module.settings.counts_per_flap
        self.flaps, self.part = module.settings.flaps, module.offset.early
        self.next = math.ceil(status.flap - self.part + 0.5)  # the flap the module reports there, less the part
        self.photos, self.order, self.target = {}, [], None

    def number(self, reported):
        return (reported + self.module.place.ahead) % self.flaps

    def distance(self, status, reported):
        """Counts from here on to the middle of a flap. Drums only turn forward."""
        away = (reported + self.part - status.flap) % self.flaps
        return round((away if away > 0.5 else away + self.flaps) * self.per_flap)

    def checks(self):
        """{flap number: what is wrong with each half}. The light is judged from all the pictures together."""
        flaps = sorted(self.photos)
        return check_flaps([self.photos[f].astype("float32") for f in flaps], flaps, self.module.place)


def visit(board, camera, stops):
    """Send each module to a flap and take its picture. stops: [(turn, the flap it should report)].

    A module that doesn't arrive gets a problem.
    """
    addresses = [turn.module.address for turn, _ in stops]
    for turn, reported in stops:
        status = board.status(turn.module.address)
        distance = turn.distance(status, reported)
        turn.target = status.count + distance
        board.move(turn.module.address, f"go {distance}")
    statuses = wait_idle(board, addresses)
    picture = camera.picture()
    for turn, reported in stops:
        off = (statuses[turn.module.address].count - turn.target) / turn.per_flap
        if abs(off) > MISSED:
            side = "past" if off > 0 else "short of"
            turn.module.problem = f"stopped {abs(off):.1f} flaps {side} flap {turn.number(reported)}"
            continue
        turn.photos[reported % turn.flaps] = surroundings(turn.module.box, picture).max(axis=2)
        turn.order.append(reported % turn.flaps)


def slipped(turn):
    """How many flaps the drum moved against its encoder during the turn, or 0."""
    last = turn.order[-LAST:]
    module = turn.module
    photos = [turn.photos[f].astype("float32") for f in last]
    place = find_place(photos, last, [module.place.drum], module.place.view)
    if not place or not place.clear:
        return 0
    return (place.ahead - module.place.ahead + turn.flaps // 2) % turn.flaps - turn.flaps // 2


def check(board, camera, modules, say=silent):
    """Check all the flaps of measured modules. Fills in `faults` and `checked`, or `problem`.

    Modules whose flaps weren't recognized are left alone.
    """
    known = [m for m in modules if m.early is not None]
    turns = [Turn(m, board.status(m.address)) for m in known]

    def running():
        return [turn for turn in turns if not turn.module.problem]

    for step in range(max((turn.flaps for turn in turns), default=0)):
        if stops := [(turn, turn.next + step) for turn in running() if step < turn.flaps]:
            say(f"Looking at every flap: {step + 1} of {max(turn.flaps for turn in turns)}")
            visit(board, camera, stops)
    first = {}
    for turn in running():
        say(f"Comparing the flaps of module {turn.module.address}")
        if moved := slipped(turn):
            turn.module.problem = f"the drum slipped {abs(moved)} flap{'s' * (abs(moved) > 1)} during the turn"
        else:
            first[turn.module.address] = turn.checks()
    # The light changes and a flap may hang for a moment, so it is only faulty when a second picture says so too.
    again = {
        address: [f for f in turn.order if set(first[address][turn.number(f)]) - {None, NOT_CHECKED}]
        for turn in running()
        for address in [turn.module.address]
    }
    while stops := [(t, again[t.module.address].pop(0)) for t in running() if again[t.module.address]]:
        say(f"Looking again at {len(stops) + sum(map(len, again.values()))} flaps")
        visit(board, camera, stops)
    for turn in running():
        seen = first[turn.module.address]
        both = {
            number: tuple(now if before else None for before, now in zip(seen[number], problems, strict=True))
            for number, problems in turn.checks().items()
        }
        turn.module.faults, turn.module.checked = join_faults(both, turn.flaps), len(both)
    return modules
