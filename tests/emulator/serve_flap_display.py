"""Runs in the container of Split-Flap-Display-Emulator: starts the firmware built in /out and passes it on.

usage: serve_flap_display.py HARDWARE [options for flapsim run]

The firmware's web page and the emulator's control API only listen inside the container, so they are passed on to ports
5701 and 5702. Prints "ready", the address the control API thinks it has, and the key to it.
"""

import json
import pathlib
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

OUT = pathlib.Path("/tmp/run")


def pump(source, target):
    try:
        while data := source.recv(65536):
            target.sendall(data)
    except OSError:
        pass
    for side in (source, target):
        try:
            side.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def forward(port, target):
    server = socket.create_server(("0.0.0.0", port))

    def accept():
        while True:
            client, _ = server.accept()
            try:
                inside = socket.create_connection(target)
            except OSError:
                client.close()
                continue
            for pair in ((client, inside), (inside, client)):
                threading.Thread(target=pump, args=pair, daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()


command = ["flapsim", "run", "--mode", "native", "--native-build", "/out/native-build", "--scenario", "hold"]
command += ["--control-port", "0", "--out", str(OUT), "--hardware", *sys.argv[1:]]
flapsim = subprocess.Popen(command, stdout=sys.stderr)
while True:
    if flapsim.poll() is not None:
        sys.exit(f"flapsim ended with {flapsim.returncode}")
    try:
        run, key = json.loads((OUT / "run.json").read_text()), (OUT / "control-token").read_text().strip()
        page, control = run["endpoint"], run["control"]["endpoint"]
        page, control = (urlsplit(e if "//" in e else f"//{e}") for e in (page, control))
        break
    except (KeyError, OSError, TypeError, ValueError):  # not written yet
        time.sleep(0.1)
forward(5701, (page.hostname, page.port))
forward(5702, (control.hostname, control.port))
print("ready", control.netloc, key, flush=True)
sys.exit(flapsim.wait())
