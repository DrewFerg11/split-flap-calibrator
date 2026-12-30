"""sfcal: measure a display with a webcam."""

import argparse
import os
import signal
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import cv2

from .artwork import ArtworkError, load_drums
from .check import check
from .faults import NOT_CHECKED
from .measure import measure
from .offsets import IN_THE_MIDDLE, RESTORED, BackupError, calibrate, read_backup, undo

NAME = "Split-Flap-Display"  # the other kind of display, see split_flap_display/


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


def report_offsets(changes, left):
    print("module  stopped early by      now   offset         result")
    for c in changes:
        now = "" if c.after is None else f"{c.after:+.2f}"
        print(f"{c.address:>6}  {c.before:>+11.2f} flap  {now:>7}   {c.old:>5} > {c.new:<5}  {c.result}")
    for address, why in sorted(left.items()):
        print(f"{address:>6}  {'':>16}  {'':>7}   {'':>13}  not changed: {why}")


def run(command, board, camera, addresses, drums, folder):
    """Do what a command asks and print the result. Gives the exit code.

    calibrate: 0 when every module is fine. The others: 0 when every module could be measured, however far off it is.
    """
    if command == "calibrate":
        modules, changes, left, _ = calibrate(board, camera, addresses, drums, folder)
        report_offsets(changes, left)
        fine = {c.address for c in changes if c.result == "saved"} | {
            a for a, why in left.items() if why == IN_THE_MIDDLE
        }
        return 0 if fine == {m.address for m in modules} else 1
    modules = measure(board, camera, addresses, drums=drums)
    if command == "check":
        check(board, camera, modules)
    report(modules, flaps_known=bool(drums))
    print("No settings were saved.")
    return 1 if any(m.problem or (drums and m.early is None) for m in modules) else 0


def add_port(real):
    real.add_argument(
        "--port",
        required=True,
        help="the display: its address, such as http://192.168.1.20, or for split-flap also its USB port, such as COM6",
    )


def open_board(port, may_save):
    if "://" in port:
        from .web_board import WebBoard

        return WebBoard(port, os.environ.get("SFCAL_PASSWORD"), may_save)
    from .board import SerialBoard

    return SerialBoard(port, may_save)


def add_folder(real):
    real.add_argument("--backup", default="backup", help="the folder for the old settings (default: backup)")


def add_camera(real):
    real.add_argument("--camera", type=int, default=0, help="which camera, counted from 0 (default: 0)")
    real.add_argument("--exposure", type=float, help="lock the exposure at this value (depends on the camera)")


def look(camera, file):
    """Save one picture, to aim the camera with."""
    picture = camera.picture()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(cv2.imencode(".jpg", picture)[1].tobytes())
    height, width = picture.shape[:2]
    burnt = 100 * (picture.min(axis=2) >= 250).mean()
    print(f"{file}: {width} x {height}, brightness {picture.mean():.0f} of 255, {burnt:.1f}% burnt out")


def add_real_board(real):
    add_port(real)
    add_camera(real)
    real.add_argument(
        "--modules",
        type=addresses,
        required=True,
        help="such as 1-9. split-flap: their addresses. Split-Flap-Display: counted from the top left, row by row",
    )
    real.add_argument("--flaps", help="split-flap only: the app's flap-sets.json, to recognize the flaps")
    real.add_argument(
        "--outlines",
        type=outline,
        action="append",
        default=[],
        metavar="DRUM=FILE",
        help="split-flap only: the lines a drum's flaps were printed from, for icons and arrows; once for each drum",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sfcal", description=__doc__)
    parser.add_argument("--version", action="version", version=f"sfcal {version('split_flap_calibrator')}")
    commands = parser.add_subparsers(dest="command", required=True)
    aim = commands.add_parser("look", help="save one picture, to aim the camera (doesn't touch the display)")
    add_camera(aim)
    aim.add_argument("--save", type=Path, default=Path("runs/look.jpg"), help="the file (default: runs/look.jpg)")
    add_real_board(commands.add_parser("measure", help="measure a real board (moves it, saves no settings)"))
    add_real_board(commands.add_parser("check", help="measure, then look at every flap (saves no settings)"))
    saves = commands.add_parser("calibrate", help="measure, save new offsets and measure again; undo puts them back")
    add_real_board(saves)
    add_folder(saves)
    back = commands.add_parser("undo", help="put back the settings that calibrate changed (doesn't move anything)")
    add_port(back)
    add_folder(back)
    back.add_argument("file", nargs="?", help="which file with old settings (default: the newest)")
    page = commands.add_parser("serve", help="a web page that takes the pictures with this computer's camera")
    page.add_argument("--port", type=int, default=8080, help="the page's port (default: 8080)")
    page.add_argument("--host", default="127.0.0.1", help="the address to listen on (default: this computer only)")
    page.add_argument(
        "--name", action="append", default=[], help="another name the page is opened by, when it is behind HTTPS"
    )
    page.add_argument("--data", default="sfcal-data", help="the folder for the flap list and old settings")
    page.add_argument("--demo", action="store_true", help="a simulated display, no real one or camera needed")
    page.add_argument("--display", choices=["split-flap", NAME], default="split-flap", help="which kind --demo shows")
    simulated = commands.add_parser("sim", help="measure a simulated display")
    simulated.add_argument("--display", choices=["split-flap", NAME], default="split-flap", help="which kind")
    simulated.add_argument("--run", choices=["measure", "check", "calibrate"], default="measure")
    simulated.add_argument("--seed", type=int, default=0)
    options = parser.parse_args(argv)

    if options.command == "sim" and options.display == NAME:
        from .split_flap_display.cli import run as run_display
        from .split_flap_display.sim import SimDisplay

        display = SimDisplay(options.seed)
        with tempfile.TemporaryDirectory() as folder:
            return run_display(options.run, display, display, list(display.drums), folder)

    if options.command == "sim":
        from .sim import SimBoard, demo_drums

        board = SimBoard(options.seed)
        with tempfile.TemporaryDirectory() as folder:
            return run(options.run, board, board, list(board.early), demo_drums(), folder)

    from .board import BoardError

    if options.command == "serve":
        from .server import Service, make_server
        from .sim import SimBoard
        from .split_flap_display.sim import SimDisplay

        demo = (SimDisplay if options.display == NAME else SimBoard)() if options.demo else None
        service = Service(options.data, demo, os.environ.get("SFCAL_PASSWORD"))
        server = make_server(service, options.host, options.port, options.name)
        print(f"Open http://localhost:{options.port} (Ctrl+C stops it)", flush=True)
        signal.signal(signal.SIGTERM, signal.default_int_handler)  # how Docker stops it
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopping", flush=True)
        service.runner.finish()
        return 0

    if options.command != "look" and "://" in options.port:
        from .web import is_split_flap_display

        try:  # asking doesn't move anything
            other = is_split_flap_display(options.port)
        except BoardError as error:
            print(f"Stopped: {error}", file=sys.stderr)
            return 1
        if other:
            from .split_flap_display.cli import main as main_display

            signal.signal(signal.SIGTERM, signal.default_int_handler)  # as below
            return main_display(options, parser.error)

    if options.command == "undo":
        file = options.file or max(Path(options.backup).glob("offsets-*.json"), default=None)
        if file is None:
            parser.error(f"there are no old settings in {options.backup}")
        try:
            read_backup(file)
        except (BackupError, OSError) as error:
            parser.error(str(error))
        try:
            board = open_board(options.port, may_save=True)
            try:
                results = undo(board, file)
            finally:
                board.close()
        except (BoardError, OSError) as error:
            print(f"Stopped: {error}", file=sys.stderr)
            return 1
        for address, uid, result in results:
            print(f"module {address or '?'} ({uid}): {result}")
        return 0 if all(result.startswith(RESTORED) for _, _, result in results) else 1

    from .camera import Camera, CameraError

    if options.command == "look":
        try:
            camera = Camera(options.camera, exposure=options.exposure)
            try:
                look(camera, options.save)
            finally:
                camera.close()
        except (CameraError, OSError) as error:
            print(f"Stopped: {error}", file=sys.stderr)
            return 1
        return 0

    if options.command != "measure" and options.flaps is None:
        parser.error(f"{options.command} needs --flaps, to know what every flap should show")
    if options.outlines and not options.flaps:
        parser.error("--outlines needs --flaps")
    try:  # before anything moves
        drums = load_drums(options.flaps, dict(options.outlines)) if options.flaps is not None else []
    except (ArtworkError, OSError) as error:
        parser.error(f"can't use the flap list: {error}")
    folder = getattr(options, "backup", None)
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # so being told to end also puts unproven offsets back
    try:
        board = open_board(options.port, may_save=options.command == "calibrate")
        try:
            camera = Camera(options.camera, exposure=options.exposure)
            try:
                return run(options.command, board, camera, options.modules, drums, folder)
            finally:
                camera.close()
        finally:
            board.close()
    except (BoardError, CameraError, OSError) as error:  # OSError: the port, or the folder for old settings
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
