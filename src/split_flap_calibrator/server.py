"""The web page: it takes the pictures with the browser's camera, starts runs and shows their results.

Only for the person at the computer: it answers to its own names only, and commands only from its own page.
"""

import json
import os
import re
import tempfile
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import cv2

from .artwork import ArtworkError, load_drums
from .board import BoardError
from .offsets import BackupError, undo
from .run import Runner

LOCAL = ("localhost", "127.0.0.1", "[::1]")
LARGEST = 32 * 1024 * 1024  # bytes in one request: a camera picture is about 1 MB
PAGE = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/page.css": ("page.css", "text/css; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
}
SAFE = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'",
    "Permissions-Policy": "camera=(self), microphone=()",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Service:
    """What the page can ask for. demo: a simulated board instead of a controller and a camera."""

    def __init__(self, folder, demo=None, password=None):
        self.folder, self.demo, self.password = Path(folder), demo, password
        self.backups = self.folder / "backup"
        self.runner = Runner()
        self.folder.mkdir(parents=True, exist_ok=True)

    # The flap list and the outlines are kept, so they are chosen once.

    def drums(self, folder=None):
        folder = folder or self.folder
        outlines = {f.name[len("outlines-") : -len(".json")]: f for f in sorted(folder.glob("outlines-*.json"))}
        if not (folder / "flap-sets.json").exists():
            return []
        return load_drums(folder / "flap-sets.json", outlines)

    def flaps(self):
        """What is known about the flaps, for the page."""
        if self.demo:
            return {"drums": ["name", "digit"], "outlines": [], "error": None}
        outlines = [f.name[len("outlines-") : -len(".json")] for f in sorted(self.folder.glob("outlines-*.json"))]
        try:
            return {"drums": [d.name for d in self.drums()], "outlines": outlines, "error": None}
        except (ArtworkError, OSError) as error:
            return {"drums": [], "outlines": outlines, "error": str(error)}

    def save_flaps(self, body):
        """Keep a new flap list and its outlines, if they can be used together. They replace the old ones."""
        listed, outlines = body.get("list"), body.get("outlines", {})
        if not isinstance(listed, dict) or not isinstance(outlines, dict):
            raise Refused(400, "choose the app's flap list")
        if bad := [name for name in outlines if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name)]:
            raise Refused(400, f"{bad[0]!r} isn't the name of a drum")
        new = {"flap-sets.json": listed} | {f"outlines-{name}.json": data for name, data in outlines.items()}
        with tempfile.TemporaryDirectory(dir=self.folder) as trial:
            for name, data in new.items():
                (Path(trial) / name).write_text(json.dumps(data), encoding="utf-8")
            try:
                self.drums(Path(trial))
            except ArtworkError as error:
                raise Refused(400, str(error).replace(trial + os.sep, "")) from error
            for old in self.folder.glob("outlines-*.json"):
                old.unlink()
            for name in new:
                os.replace(Path(trial) / name, self.folder / name)
        return self.flaps()

    def open_board(self, url, password=None, may_save=False):
        if self.demo:
            return self.demo
        from .web_board import WebBoard

        return WebBoard(url, password or self.password, may_save)

    def connect(self, body):
        """The modules a controller knows. Nothing moves."""
        board = self.open_board(str(body.get("controller", "")), body.get("password"))
        places = [{"address": a, "row": row, "column": column} for a, row, column in board.layout()]
        return {"modules": places, "flaps": self.flaps(), "undo": self.newest_backup() is not None}

    def start(self, body):
        try:
            addresses = [int(a) for a in body["modules"]]
            command, owner = str(body["command"]), str(body["owner"])
        except (KeyError, TypeError, ValueError) as error:
            raise Refused(400, "choose the modules in view") from error
        drums = self.demo.demo_drums() if self.demo else self.drums()
        if command != "measure" and not drums:
            raise Refused(400, "choose the app's flap list first, to know what every flap should show")
        url, password = str(body.get("controller", "")), body.get("password")
        board = partial(self.open_board, url, password, may_save=command == "calibrate")
        self.runner.start(command, owner, board, addresses, drums, self.backups)
        return {}

    def newest_backup(self):
        return max(self.backups.glob("offsets-*.json"), default=None)

    def undo(self, body):
        with self.runner.alone("Putting the old offsets back"):  # no run can start or be going on in here
            file = self.newest_backup()
            if file is None:
                raise Refused(404, "there is nothing to undo")
            board = self.open_board(str(body.get("controller", "")), body.get("password"), may_save=True)
            results = undo(board, file)
        return {"file": file.name, "modules": [{"address": a, "uid": uid, "text": text} for a, uid, text in results]}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def __init__(self, service, names, *args):
        self.service, self.names = service, names
        super().__init__(*args)

    def log_message(self, *args):
        pass

    def reply(self, status, data, kind="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        for name, value in {**SAFE, "Content-Type": kind, "Content-Length": str(len(data))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def check_sender(self):
        """Other web sites can send requests here through the browser. They can't fake these two headers."""
        host = self.headers.get("Host", "")
        name = host if host.endswith("]") else host.rsplit(":", 1)[0]
        if name.lower() not in self.names:
            raise Refused(403, f"unknown name {name}: open the page at localhost, or start sfcal serve with --name")
        if self.command != "GET" and self.headers.get("X-Sfcal") != "1":
            raise Refused(403, "commands only come from the page itself")
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != host:
            raise Refused(403, "commands only come from the page itself")

    def body(self):
        size = int(self.headers.get("Content-Length") or 0)
        if size > LARGEST:
            self.close_connection = True
            raise Refused(413, "that is too large")
        return self.rfile.read(size)

    def handle_request(self, route):
        try:
            data = self.body()
            self.check_sender()
            route(urlsplit(self.path), data)
        except Refused as error:
            self.reply(error.status, {"error": str(error)})
        except (BoardError, ArtworkError, BackupError) as error:
            self.reply(502 if isinstance(error, BoardError) else 400, {"error": str(error)})
        except ValueError as error:
            self.reply(400, {"error": str(error)})
        except (ConnectionError, TimeoutError):  # the page was closed
            self.close_connection = True

    def do_GET(self):
        self.handle_request(self.get)

    def do_POST(self):
        self.handle_request(self.post)

    def get(self, url, _):
        if url.path in PAGE:
            name, kind = PAGE[url.path]
            self.reply(200, (files(__package__) / "page" / name).read_bytes(), kind)
        elif url.path == "/api/state":
            seen = parse_qs(url.query).get("seen", [None])[0]
            version, state = self.service.runner.look(seen and int(seen))
            self.reply(200, {"version": version} | state)
        elif url.path == "/api/about":
            self.reply(200, {"demo": bool(self.service.demo), "flaps": self.service.flaps()})
        elif url.path == "/api/demo.jpg" and self.service.demo:
            picture = cv2.imencode(".jpg", self.service.demo.picture(), [cv2.IMWRITE_JPEG_QUALITY, 95])[1]
            self.reply(200, picture.tobytes(), "image/jpeg")
        else:
            raise Refused(404, "not found")

    def post(self, url, data):
        if url.path == "/api/picture":
            query = parse_qs(url.query)
            owner, number = query.get("owner", [""])[0], int(query.get("number", ["0"])[0])
            self.reply(200, {"used": self.service.runner.deliver(owner, number, data)})
            return
        body = json.loads(data or b"{}")
        if not isinstance(body, dict):
            raise Refused(400, "expected a JSON object")
        actions = {
            "/api/connect": self.service.connect,
            "/api/flaps": self.service.save_flaps,
            "/api/start": self.service.start,
            "/api/undo": self.service.undo,
            "/api/stop": lambda _: self.service.runner.stop() or {},
        }
        if url.path not in actions:
            raise Refused(404, "not found")
        self.reply(200, actions[url.path](body))


def make_server(service, host="127.0.0.1", port=8080, names=()):
    known = {name.lower() for name in (*LOCAL, *names)}
    server = ThreadingHTTPServer((host, port), partial(Handler, service, known))
    server.daemon_threads = True
    return server
