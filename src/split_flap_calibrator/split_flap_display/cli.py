"""What sfcal prints about a Split-Flap-Display."""

import numpy as np

from .measure import measure

NAMED = 8  # wrong letters are listed up to this many


def report(modules, letters):
    print("module  wrong now  stops early by  uneven by   result")
    for m in modules:
        if m.problem:
            print(f"{m.number:>6}  {'':>9}  {'':>14}  {'':>9}   {m.problem}")
            continue
        usual = float(np.median(m.early))
        uneven = float(np.abs(m.early - usual).max())
        wrong = [letters[i] if i else "blank" for i in m.wrong]
        named = f"wrong: {' '.join(wrong)}" if 0 < len(wrong) <= NAMED else "measured"
        print(f"{m.number:>6}  {len(wrong):>9}  {usual:>+9.2f} flap  {uneven:>4.2f} flap   {named}")


def run(board, camera, numbers):
    """Measure and print the result. Gives the exit code: 0 when every module could be measured."""
    modules = measure(board, camera, numbers)
    report(modules, board.letters)
    print("No settings were saved. The letters are still mixed up from this: send the display a text to clear them.")
    return 1 if any(m.problem for m in modules) else 0
