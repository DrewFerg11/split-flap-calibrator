"""Runs a wall of split-flap-emulator: its console on TCP port 5601, the drums' true places on port 5602. Linux only.

python3 bridge.py <sfemu-native-wall> <sfemu-module> <rows of three modules> <seed>
"""

import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading


def wall_file(rows, seed):
    pick = random.Random(seed)
    modules = [
        {
            "size": "200mm" if column == 0 else "33mm",
            "counts_per_revolution": 10856,
            "hall_offset_degrees": round(pick.uniform(-3, -1), 2),
            "backlash_degrees": round(pick.uniform(0.3, 0.6), 2),
            "uid": f"{row:02x}{column:02x}" + "ab" * 10,
            "row": row,
        }
        for row in range(rows)
        for column in range(3)
    ]
    return {"schema": 1, "rows": rows, "modules": modules}


def listen(port):
    return socket.create_server((os.environ.get("BRIDGE_HOST", "127.0.0.1"), port))


def main():
    wall, module, rows, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    consoles, questions = listen(5601), listen(5602)  # first, so "ready" is never said with a port already taken
    folder = tempfile.mkdtemp()
    os.mkdir(f"{folder}/settings")
    with open(f"{folder}/wall.json", "w") as file:
        json.dump(wall_file(rows, seed), file)
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    command = [wall, f"{folder}/wall.json", module, str(seed), f"{folder}/settings", str(theirs.fileno()), "max"]
    run = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=[theirs.fileno()])
    theirs.close()
    ours.settimeout(10)
    console = []

    def output():
        while data := os.read(run.stdout.fileno(), 4096):
            for client in list(console):
                try:
                    client.sendall(data)
                except OSError:
                    console.remove(client)
        os._exit(run.wait())

    def places():
        while True:
            client = questions.accept()[0]
            for line in client.makefile():
                ours.send(line.strip().encode())
                client.sendall(ours.recv(200) + b"\n")

    threading.Thread(target=output, daemon=True).start()
    threading.Thread(target=places, daemon=True).start()
    print("ready", flush=True)
    while True:
        client = consoles.accept()[0]
        console.append(client)
        while data := client.recv(4096):
            run.stdin.write(data)
            run.stdin.flush()


main()
