"""sfcal: measure a display with a webcam."""

import argparse
import sys

from .measure import SPOTS, measure


def addresses(text):
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def report(modules):
    print("module  stops early by  spread   result")
    for m in modules:
        if m.offset:
            print(f"{m.address:>6}  {m.offset.early:>+8.2f} flap  {m.offset.spread:>6.2f}   measured")
        else:
            print(f"{m.address:>6}  {'':>13}  {'':>6}   {m.problem}")
    print("Part of a flap only: a module that is off by whole flaps looks the same here. No settings were saved.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sfcal", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    real = commands.add_parser("measure", help="measure a real board (moves it, saves no settings)")
    real.add_argument("--port", required=True, help="the controller's USB port, such as COM6 or /dev/ttyACM0")
    real.add_argument("--camera", type=int, default=0)
    real.add_argument("--exposure", type=float, help="lock the exposure at this value (depends on the camera)")
    real.add_argument("--modules", type=addresses, required=True, help="addresses, such as 1-9")
    simulated = commands.add_parser("sim", help="measure a simulated 3 x 3 board")
    simulated.add_argument("--seed", type=int, default=0)
    options = parser.parse_args(argv)

    if options.command == "sim":
        from .sim import SimBoard

        board = SimBoard(options.seed)
        modules = measure(board, board, list(board.early), SPOTS)
    else:
        from .board import SerialBoard
        from .camera import Camera

        board = SerialBoard(options.port)
        try:
            camera = Camera(options.camera, exposure=options.exposure)
            try:
                modules = measure(board, camera, options.modules)
            finally:
                camera.close()
        finally:
            board.close()
    report(modules)
    return 1 if any(m.problem for m in modules) else 0


if __name__ == "__main__":
    sys.exit(main())
