"""A stand-in for a Split-Flap-Display's web API, written after src/SplitFlapWebServer.cpp there. Behind it is a
simulated display."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from split_flap_calibrator.split_flap_display.sim import MAGNET, STEPS


class FlapDisplay:
    def __init__(self, display, offset=0):
        self.display, self.requests, self.lose = display, [], 0
        self.cut = 0  # answers to questions that break off half way
        self.completed = self.extra = 0  # finished commands, and moves the display made by itself
        self.offsets = [offset] * len(display.drums)
        half = len(self.offsets) // 2
        rows = [",".join(map(str, row)) for row in (self.offsets[:half], self.offsets[half:])]
        self.settings = {"charset": len(display.letters), "displayOffset": 0, "magnetPosition": MAGNET, "maxVel": 15}
        self.settings |= {"stepsPerRot": STEPS, "wireOffsets": rows[0], "wire1Offsets": rows[1]}
        self.settings |= {"ssid": "a network", "password": "a secret"}
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                stand_in.answer(self, "GET")

            def do_POST(self):
                stand_in.answer(self, "POST")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def answer(self, request, method):
        body = json.loads(request.rfile.read(int(request.headers.get("Content-Length") or 0)) or "{}")
        self.requests.append((method, request.path, body))
        status, reply = self.route(method, request.path, body)
        if method == "POST" and self.lose:
            self.lose -= 1
            return  # done, but the answer gets lost
        data = b"" if reply is None else json.dumps(reply).encode()
        if method == "GET" and self.cut:
            self.cut -= 1
            data = data[: len(data) // 2]
        request.send_response(status)
        request.send_header("Content-Length", str(len(data)))
        request.end_headers()
        request.wfile.write(data)

    def route(self, method, path, body):
        match method, path:
            case "GET", "/version":
                return 200, {"version": "v1.4.2"}
            case "GET", "/settings":
                return 200, self.settings
            case "GET", "/calibration":
                return 200, self.state()
            case "POST", "/calibration/move":
                if body["action"] == "home":
                    self.display.home()
                else:
                    steps = body["steps"]
                    if len(steps) != len(self.offsets) or not all(0 <= s < STEPS for s in steps):
                        return 400, {"type": "error", "message": "steps must be within one forward rotation"}
                    self.display.jog(dict(enumerate(steps, 1)))
                self.completed += 1
                return 202, {"type": "success"}
            case "POST", "/calibration":
                for module in body["modules"]:
                    if len(module["flaps"]) not in (0, len(self.display.letters)):
                        return 400, {"type": "error", "message": "flaps needs one value per character"}
                    self.display.save({module["index"] + 1: {k: module[k] for k in ("stepsPerRot", "flaps")}})
                self.completed += 1
                return 202, {"type": "success"}
        return 404, None

    def state(self):
        modules = []
        for number, drum in self.display.drums.items():
            offset = self.offsets[number - 1]
            module = {"index": number - 1, "enabled": drum.enabled} | drum.saved
            module |= {"magnetPosition": MAGNET + offset, "position": (drum.position + MAGNET + offset) % drum.steps}
            module |= {"lastRevolution": drum.last_turn, "missedMagnets": drum.lost, "homingFailures": 0}
            modules.append(module)
        moves = self.display.moves + self.extra
        return {"busy": False, "completed": self.completed, "moves": moves, "modules": modules}
