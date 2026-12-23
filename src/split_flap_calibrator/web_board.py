"""The controller's web API: the same board as board.SerialBoard, over the network instead of USB."""

import http.client
import json
import math
import time
from urllib.parse import urlsplit

from .board import MOVE, SAVED, BoardError, Settings, Status

QUEUE = 4  # commands the controller takes at a time


class WebBoard:
    def __init__(self, url, password=None, may_save=False, timeout=5):
        parts = urlsplit(url)
        if parts.scheme != "http" or not parts.hostname:
            raise BoardError(f"{url} isn't a controller's address, such as http://192.168.1.20")
        self.host, self.timeout, self.may_save = (parts.hostname, parts.port or 80), timeout, may_save
        self.password = {"X-Admin-Password": password} if password else {}
        self.jobs = {}  # address: the number of its last command, until that is known to have reached the module
        self.sent = {}  # address: when its last command was known to have reached it
        self.list, self.read_at = {}, 0.0
        self.patience = timeout  # seconds to keep trying to connect: a wrong address shows soon, a run holds out longer
        if any("mode" in m and "count" not in m for m in self._modules().values()):
            raise BoardError("update the controller: its web API doesn't give encoder counts and has no nudge yet")
        self.patience = 4 * timeout

    def close(self):
        pass

    def _connect(self):
        """A connection to the controller. Nothing is sent yet, so this can be tried again and again."""
        end = time.monotonic() + self.patience
        while True:
            connection = http.client.HTTPConnection(*self.host, timeout=min(2, self.timeout))
            try:
                connection.connect()
                connection.sock.settimeout(self.timeout)
                return connection
            except OSError as error:
                connection.close()
                if time.monotonic() > end:
                    raise BoardError(f"the controller can't be reached: {error or type(error).__name__}") from error
                time.sleep(0.3)

    def _call(self, method, path, body=None, tries=3):
        """(status, answer). A question is asked again when it gets lost, a command is not: it may have arrived."""
        # The controller has no HTTPS, so the password goes out only where it is asked for: with commands.
        headers = {"Content-Type": "application/json"} | ({} if method == "GET" else self.password)
        for left in reversed(range(tries if method == "GET" else 1)):
            connection = self._connect()
            try:
                connection.request(method, path, None if body is None else json.dumps(body), headers)
                reply = connection.getresponse()
                return reply.status, json.loads(reply.read())
            except (OSError, http.client.HTTPException, ValueError) as error:
                if not left:
                    raise BoardError(f"the controller doesn't answer: {error or type(error).__name__}") from error
                time.sleep(0.3)
            finally:
                connection.close()

    def _start(self, method, path, body=None):
        """Queue a job and give its number. Answer 503 means the queue is full and nothing was done, so try again."""
        end = time.monotonic() + 10
        while True:
            status, answer = self._call(method, path, body)
            if status == 202 and "job" in answer:
                return answer["job"]
            if status == 401:
                raise BoardError("the controller wants its admin password: set SFCAL_PASSWORD")
            if status != 503 or time.monotonic() > end:
                raise BoardError(f"the controller refused: {answer.get('error', status)}")
            time.sleep(0.1)

    def _finish(self, job):
        """The result of a job, once it is done."""
        end = time.monotonic() + 15
        while time.monotonic() < end:
            status, answer = self._call("GET", f"/api/jobs/{job}")
            if status == 200 and "ok" in answer:
                return answer
            if status not in (200, 202):
                break
            time.sleep(0.03)
        raise BoardError("the controller lost a command")

    def _settle(self):
        """Wait until every command has reached its module."""
        while self.jobs:
            address, job = next(iter(self.jobs.items()))
            answer = self._finish(job)
            del self.jobs[address]
            if not answer["ok"]:
                raise BoardError(f"module {address}: {answer.get('error', 'the command failed')}")
            self.sent[address] = time.monotonic()

    def _modules(self, newest=0.15):
        """What the controller knows about each module, at most `newest` seconds old. It is updated once a second."""
        if time.monotonic() - self.read_at > newest:
            status, answer = self._call("GET", "/api/modules")
            if status != 200 or not isinstance(answer, list):
                raise BoardError(f"the controller didn't list its modules (answer {status})")
            self.read_at = time.monotonic()
            self.list = {m["address"]: m for m in answer if m.get("known")}
        return self.list

    def layout(self):
        """[(address, row, column)] of the modules on the bus, row by row. Row and column can be None."""
        places = [(a, m.get("row"), m.get("column")) for a, m in self._modules().items()]
        return sorted(places, key=lambda p: (p[1] is None, p[1] or 0, p[2] or 0, p[0]))

    def move(self, address, command):
        if not MOVE.match(command):
            raise ValueError(f"refused, not a move: {command}")
        name, _, value = command.partition(" ")
        action, body = {
            "home": ("home", {}),
            "f": ("flap", {"flap": int(value or 0)}),
            "go": ("nudge", {"counts": int(value or 0)}),
        }[name]
        if address in self.jobs or len(self.jobs) >= QUEUE:
            self._settle()
        self.jobs[address] = self._start("POST", f"/api/modules/{address}/{action}", body)

    def stop(self):
        self.jobs.clear()
        for address in self._modules():
            self._finish(self._start("POST", f"/api/modules/{address}/stop", {}))

    def status(self, address):
        self._settle()
        end = time.monotonic() + 10
        while time.monotonic() < end:
            module = self._modules().get(address)
            if module and "mode" in module:
                # The list can be older than the last command: then "idle" is from before the move.
                seen = self.read_at - module["lastSeenMsAgo"] / 1000
                if seen > self.sent.get(address, -math.inf):
                    flap = module["flap"] if module["homed"] else None
                    return Status(module["mode"] == "idle", flap, module["count"])
            time.sleep(0.05)
        raise BoardError(f"module {address} doesn't answer")

    def uid(self, address, missing=BoardError):
        """The module's hardware ID. With missing=None, None when nobody answers at the address."""
        uid = self._modules().get(address, {}).get("uid")
        if uid or missing is None:
            return uid
        raise BoardError(f"module {address} doesn't answer")

    def all_settings(self, address):
        """Every setting the module has, as {name: number}."""
        for _ in range(3):
            answer = self._finish(self._start("GET", f"/api/modules/{address}/settings"))
            if answer["ok"] and answer.get("source") == "module":  # not what the controller remembers or its defaults
                return answer["values"]
        raise BoardError(f"module {address} didn't send its settings")

    def settings(self, address):
        found = self.all_settings(address)
        return Settings(found["cpr"], found["flaps"], found["foff"])

    def save_setting(self, address, name, value):
        """Save one setting and read it back."""
        if not self.may_save or name not in SAVED:
            raise ValueError(f"refused to save {name}")
        answer = self._finish(self._start("PUT", f"/api/modules/{address}/settings", {name: value}))
        if not answer["ok"] or self.all_settings(address)[name] != value:
            raise BoardError(f"module {address} didn't save {name}: {answer.get('error', 'it reads back different')}")
