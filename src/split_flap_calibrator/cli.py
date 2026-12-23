"""sfcal: measure a display with a webcam."""

import argparse
import sys

from .artwork import ArtworkError, load_drums
from .check import check
from .faults import NOT_CHECKED
from .measure import measure


def addresses(text):
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def outline(text):
    drum, _, file = text.partition("=")
    if not file:
        raise argparse.ArgumentTypeError("write it as DRUM=FILE, such as digit=digits.json")
    return drum, file


def report_faults(module):
    unknown = []
    for fault in module.faults:
        if fault.problem == NOT_CHECKED:
            unknown.append(fault.flap)
            continue
        name = module.place.drum.flaps[fault.flap].label
        half = "" if fault.half == "both" else f", {fault.half} half"
        print(f"module {module.address}, flap {fault.flap} ({name}){half}: {fault.problem}")
    if unknown:
        flaps = ", ".join(map(str, dict.fromkeys(unknown)))
        print(f"module {module.address}: no artwork to check these flaps against: {flaps}")


def report(modules, flaps_known):
    print("module  stops early by  spread   result")
    for m in modules:
        if m.early is not None:
            checked = f", {m.checked} checked" if m.checked else ""
            result = f"{m.place.drum.name} flaps recognized{checked}"
            print(f"{m.address:>6}  {m.early:>+8.2f} flap  {m.offset.spread:>6.2f}   {result}")
        elif m.offset:
            result = "flaps not recognized, so this is part of a flap only" if flaps_known else "measured"
            print(f"{m.address:>6}  {m.offset.early:>+8.2f} flap  {m.offset.spread:>6.2f}   {result}")
        else:
            print(f"{m.address:>6}  {'':>13}  {'':>6}   {m.problem}")
    for m in modules:
        report_faults(m)
    if not flaps_known:
        print("Part of a flap only: a module that is off by whole flaps looks the same here. Add --flaps to tell.")
    print("No settings were saved.")


def run(board, camera, addresses, drums, full):
    modules = measure(board, camera, addresses, drums=drums)
    return check(board, camera, modules) if full else modules


def add_real_board(real):
    real.add_argument("--port", required=True, help="the controller's USB port, such as COM6 or /dev/ttyACM0")
    real.add_argument("--camera", type=int, default=0)
    real.add_argument("--exposure", type=float, help="lock the exposure at this value (depends on the camera)")
    real.add_argument("--modules", type=addresses, required=True, help="addresses, such as 1-9")
    real.add_argument("--flaps", help="the app's flap-sets.json, to recognize the flaps")
    real.add_argument(
        "--outlines",
        type=outline,
        action="append",
        default=[],
        metavar="DRUM=FILE",
        help="the lines a drum's flaps were printed from, for icons and arrows; once for each drum",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sfcal", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add_real_board(commands.add_parser("measure", help="measure a real board (moves it, saves no settings)"))
    add_real_board(commands.add_parser("check", help="measure, then look at every flap (saves no settings)"))
    simulated = commands.add_parser("sim", help="measure a simulated 3 x 3 board")
    simulated.add_argument("--check", action="store_true", help="look at every flap too")
    simulated.add_argument("--seed", type=int, default=0)
    options = parser.parse_args(argv)

    if options.command == "sim":
        from .sim import SimBoard, demo_drums

        board = SimBoard(options.seed)
        drums = demo_drums()
        modules = run(board, board, list(board.early), drums, options.check)
    else:
        from .board import SerialBoard
        from .camera import Camera

        if options.command == "check" and options.flaps is None:
            parser.error("check needs --flaps, to know what every flap should show")
        if options.outlines and not options.flaps:
            parser.error("--outlines needs --flaps")
        try:  # before anything moves
            drums = load_drums(options.flaps, dict(options.outlines)) if options.flaps is not None else []
        except (ArtworkError, OSError) as error:
            parser.error(f"can't use the flap list: {error}")
        board = SerialBoard(options.port)
        try:
            camera = Camera(options.camera, exposure=options.exposure)
            try:
                modules = run(board, camera, options.modules, drums, options.command == "check")
            finally:
                camera.close()
        finally:
            board.close()
    report(modules, flaps_known=bool(drums))
    return 1 if any(m.problem or (drums and m.early is None) for m in modules) else 0


if __name__ == "__main__":
    sys.exit(main())
