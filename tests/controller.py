"""A stand-in for the controller's web API, written after firmware/controller/lib/sfctl/src/web.cpp in split-flap.

Commands wait in a queue of four and are answered through job numbers. The list of modules is a copy that is renewed now
and then, so it can be older than the last command. Behind it is a simulated board.
"""

import json
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Controller:
    def __init__(self, board, renew=0.05, moving=0.02, password=None, nudge=True):
        self.board, self.renew, self.moving, self.password, self.nudge = board, renew, moving, password, nudge
        self.queue, self.results, self.number = deque(), {}, 0
        self.moves, self.seen, self.requests = {}, {}, []
        self.lock, self.running = threading.Lock(), True
        self.snapshot, self.renewed = [], 0.0
        self._renew()
        controller = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                controller.answer(self, "GET")

            def do_POST(self):
                controller.answer(self, "POST")

            def do_PUT(self):
                controller.answer(self, "PUT")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._work, daemon=True).start()

    def close(self):
        self.running = False
        self.server.shutdown()
        self.server.server_close()

    def _renew(self):
        self.snapshot, self.renewed = [], time.monotonic()
        for address in self.board.saved:
            status = self.board.status(address)
            module = {"address": address, "known": True, "saved": True, "uid": self.board.uid(address)}
            module |= {"mode": "move" if address in self.moves else "idle", "homed": status.flap is not None}
            module |= {"count": status.count} if self.nudge else {}
            if status.flap is not None:
                module["flap"] = round(status.flap, 2)
            self.snapshot.append((module, self.seen.get(address, 0.0)))

    def _work(self):
        """The controller's console task: one command, then one look at the modules."""
        while self.running:
            with self.lock:
                now = time.monotonic()
                if self.queue:
                    number, work = self.queue.popleft()
                    try:
                        self.results[number] = {"ok": True} | (work() or {})
                    except ValueError as error:
                        self.results[number] = {"ok": False, "error": str(error)}
                for address in self.board.saved:
                    if address in self.moves and now > self.moves[address][0]:
                        self.board.move(address, self.moves.pop(address)[1])
                    self.seen[address] = now
                if now - self.renewed > self.renew:
                    self._renew()
            time.sleep(0.002)

    def _command(self, address, action, body):
        if address not in self.board.saved:
            raise ValueError("No module reply")
        if action == "stop":
            self.moves.pop(address, None)
            return
        command = {"home": "home", "flap": f"f {body.get('flap')}", "nudge": f"go {body.get('counts')}"}[action]
        self.moves[address] = (time.monotonic() + self.moving, command)

    def _save(self, address, body):
        for name, value in body.items():
            self.board.save_setting(address, name, value)

    def answer(self, request, method):
        body = json.loads(request.rfile.read(int(request.headers.get("Content-Length") or 0)) or "{}")
        with self.lock:
            self.requests.append((method, request.path, body))
            status, reply = self.route(request, method, request.path.strip("/").split("/")[1:], body)
        data = json.dumps(reply).encode()
        request.send_response(status)
        request.send_header("Content-Length", str(len(data)))
        request.end_headers()
        request.wfile.write(data)

    def route(self, request, method, parts, body):
        if method != "GET" and self.password and request.headers.get("X-Admin-Password") != self.password:
            return 401, {"error": "Admin password required"}
        match method, parts:
            case "GET", ["modules"]:
                now = time.monotonic()
                return 200, [m | {"lastSeenMsAgo": int((now - seen) * 1000)} for m, seen in self.snapshot]
            case "GET", ["jobs", number]:
                if int(number) not in self.results and int(number) <= self.number:
                    return 202, {"pending": True}
                return (
                    (200, self.results[int(number)]) if int(number) in self.results else (404, {"error": "Unknown job"})
                )
            case "GET", ["modules", address, "settings"]:
                work = lambda: {"source": "module", "values": self.board.all_settings(int(address))}  # noqa: E731
            case "PUT", ["modules", address, "settings"]:
                work = lambda: self._save(int(address), body)  # noqa: E731
            case "POST", ["modules", address, ("home" | "flap" | "nudge" | "stop") as action]:
                if action == "nudge" and not 1 <= body.get("counts", 0):
                    return 400, {"error": "Invalid counts"}
                work = lambda: self._command(int(address), action, body)  # noqa: E731
            case _:
                return 404, {"error": "Not found"}
        if len(self.queue) >= 4:
            return 503, {"error": "Job queue full"}
        self.number += 1
        self.queue.append((self.number, work))
        return 202, {"job": self.number}
