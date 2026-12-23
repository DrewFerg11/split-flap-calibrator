"""What is wrong with a flap: blank, in the wrong place, or not like its artwork."""

from dataclasses import dataclass

import numpy as np

from .match import FINE, read_ink, score, shrink

NOT_CHECKED = "not checked"  # there is no artwork to compare it with
GOOD, BETTER = 0.8, 0.1  # a half matches from GOOD up; another flap must beat the expected one by BETTER


@dataclass(frozen=True)
class Fault:
    flap: int  # its number on the drum
    half: str  # "top", "bottom" or "both"
    problem: str


def amount(ink, half):
    """The share of a half that is printed."""
    middle = ink.shape[0] // 2
    return float((ink[middle:] if half else ink[:middle]).mean())


def check_flap(ink, drum, number):
    """What is wrong with each half of a flap: a pair of None (nothing), NOT_CHECKED or a problem."""
    drawn = shrink(drum, FINE)
    scores = np.array([score(ink, arts) or (0, 0) for arts in drawn])
    own, whole = scores[number], scores.mean(axis=1)
    wrong = [own[h] < GOOD or scores[:, h].max() > own[h] + BETTER for h in (0, 1)]

    def looks_like(other):
        if all(amount(art, h) < 0.01 for art in drawn[other].values() for h in (0, 1)):
            return "blank"
        solid = all(amount(art, h) > 0.95 for art in drawn[other].values() for h in (0, 1))
        return f"looks like {'a color flap' if solid else drum.flaps[other].label}"

    other = int(whole.argmax())
    if any(wrong) and scores[other].min() >= GOOD and whole[other] >= whole[number] + BETTER / 2:
        return (looks_like(other),) * 2
    if not drawn[number]:  # one half alone proves nothing: part of an icon may look like part of a digit
        return (NOT_CHECKED,) * 2
    problems = [None, None]
    for h in (0, 1):
        other = int(scores[:, h].argmax())
        if not wrong[h]:
            continue
        if amount(ink, h) < 0.3 * max(amount(art, h) for art in drawn[number].values()):
            problems[h] = "blank"
        elif scores[other][h] >= max(GOOD, own[h] + BETTER):
            problems[h] = looks_like(other)
        else:
            problems[h] = "doesn't match"
    return tuple(problems)


def join_faults(checks, count):
    """One line for each fault. checks: {flap number: the pair from check_flap}. count: flaps on the drum."""
    faults, used = [], set()
    for n in sorted(checks):
        after = (n + 1) % count
        # One printed flap carries the top half of n and the bottom half of n + 1.
        if checks[n][0] == "blank" and checks.get(after, (None, None))[1] == "blank" and checks[n][1] != "blank":
            faults.append(Fault(n, "both", f"the printed flap with the top of {n} and the bottom of {after} is blank"))
            used |= {(n, 0), (after, 1)}
    for n, (top, bottom) in sorted(checks.items()):
        if top and top == bottom:
            faults.append(Fault(n, "both", top))
            continue
        for h, problem in enumerate((top, bottom)):
            if problem and (n, h) not in used:
                faults.append(Fault(n, ("top", "bottom")[h], problem))
    return sorted(faults, key=lambda f: f.flap)


def check_flaps(photos, flaps, place):
    """{flap number: the pair from check_flap}. flaps[i]: the flap the module reported in photos[i]."""
    count, checks = len(place.drum.flaps), {}
    for ink, flap in zip(read_ink(photos, place.view, place.drum.width), flaps, strict=True):
        number = (flap + place.ahead) % count
        checks.setdefault(number, check_flap(ink, place.drum, number))
    return checks


def find_faults(photos, flaps, place):
    """The faults of the flaps in these photos, see check_flaps."""
    return join_faults(check_flaps(photos, flaps, place), len(place.drum.flaps))
