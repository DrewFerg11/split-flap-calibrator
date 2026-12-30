"""Talking to a display over the network, and finding out which kind it is."""

import http.client
import json
import time
from urllib.parse import urlsplit

from .board import BoardError


class Web:
    """Requests to one address, with a new connection for each."""

    def __init__(self, url, password=None, timeout=5):
        parts = urlsplit(url)
        if parts.scheme != "http" or not parts.hostname:
            raise BoardError(f"{url} isn't the address of a display, such as http://192.168.1.20")
        self.host, self.timeout = (parts.hostname, parts.port or 80), timeout
        self.password = {"X-Admin-Password": password} if password else {}
        self.tries = 3  # how often to ask the same question
        self.patience = timeout  # seconds to keep trying to connect: a wrong address shows soon, a run holds out longer

    def _connect(self):
        """A connection to the display. Nothing is sent yet, so this can be tried again and again."""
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
                    raise BoardError(f"the display can't be reached: {error or type(error).__name__}") from error
                time.sleep(0.3)

    def _call(self, method, path, body=None):
        """(status, answer). A question is asked again when it gets lost, a command is not: it may have arrived."""
        # The controller has no HTTPS, so the password goes out only where it is asked for: with commands.
        headers = {"Content-Type": "application/json"} | ({} if method == "GET" else self.password)
        for left in reversed(range(self.tries if method == "GET" else 1)):
            connection = self._connect()
            try:
                connection.request(method, path, None if body is None else json.dumps(body), headers)
                reply = connection.getresponse()
                data = reply.read()
                if reply.status == 404 and not data.startswith(b"{"):
                    return 404, {}  # there is no such page, and nothing more to say about it
                return reply.status, json.loads(data)
            except (OSError, http.client.HTTPException, ValueError) as error:
                if not left:
                    raise BoardError(f"the display doesn't answer: {error or type(error).__name__}") from error
                time.sleep(0.3)
            finally:
                connection.close()


def is_split_flap_display(url, timeout=5):
    """Whether this address is a Split-Flap-Display. If not, it should be a split-flap controller."""
    web = Web(url, timeout=timeout)
    status, answer = web._call("GET", "/calibration")
    if status == 503:
        raise BoardError("the Split-Flap-Display is still starting: try again in a moment")
    if status == 200 and "modules" in answer:
        return True
    status, answer = web._call("GET", "/version")  # only a Split-Flap-Display has this page
    if status == 200 and "version" in answer:
        raise BoardError(
            f"this Split-Flap-Display has firmware {answer['version']}, which can't be calibrated yet: update it"
        )
    return False
