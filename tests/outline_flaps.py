"""Makes default-flaps.json from the print files: python tests/outline_flaps.py ../Split-Flap-Display/STL/Flaps

Each folder holds one flap. Its front has the top half of a letter, its back the bottom half of the next one.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from split_flap_calibrator.split_flap_display.board import LETTERS
from split_flap_calibrator.split_flap_display.letters import SHAPES

WIDTH, HEIGHT = 33.1, 33.8  # mm, of a flap and of a letter
FRONT, BACK = -0.6, 0.0  # mm, where the print ends on either side
ROUGH = 0.01  # mm a corner may be off its line before it is kept


def triangles(file):
    data = file.read_bytes()
    count = int.from_bytes(data[80:84], "little")
    facet = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("more", "<u2")])
    return np.frombuffer(data, facet, count, 84)["corners"]


def straight(before, here, after):
    (ax, ay), (bx, by), (cx, cy) = before, here, after
    return abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) <= ROUGH * max(np.hypot(cx - ax, cy - ay), ROUGH)


def outlines(corners, side):
    """The edges of the printed side as closed lines: the edges that only one triangle has."""
    edges = set()
    for triangle in corners[np.all(np.abs(corners[:, :, 1] - side) < 1e-3, axis=1)]:
        points = [(round(float(x), 3), round(float(z), 3)) for x, _, z in triangle]
        for a, b in zip(points, points[1:] + points[:1], strict=True):
            if (b, a) in edges:
                edges.remove((b, a))
            elif a != b:
                edges.add((a, b))
    after = defaultdict(list)
    for a, b in sorted(edges):
        after[a].append(b)
    while start := next((a for a, ends in after.items() if ends), None):
        line = [start]
        while after[line[-1]]:
            line.append(after[line[-1]].pop())
        if line.pop() != start:
            raise ValueError("a line isn't closed")
        kept = [line[0]]
        for here, following in zip(line[1:], line[2:] + line[:1], strict=True):
            if not straight(kept[-1], here, following):
                kept.append(here)
        yield kept


def half(folder, side):
    for file in sorted(folder.glob("*.stl")):
        corners = triangles(file)
        depth = np.ptp(corners[:, :, 1])
        if depth < 0.3 and np.abs(corners[:, :, 1] - side).min() < 0.02:  # the print, not the flap itself
            yield from outlines(corners, side)


def main(folder):
    letters, items = LETTERS[37], []
    names = ["Blank" if letter == " " else letter for letter in letters]
    for i, letter in enumerate(letters):
        top = half(folder / f"Flap{names[i]}{names[(i + 1) % len(names)]}", FRONT)
        bottom = half(folder / f"Flap{names[i - 1]}{names[i]}", BACK)
        lines = [[(x, z) for x, z in line] for line in top] + [[(x, -z) for x, z in line] for line in bottom]
        contours = [{"pts": [[round(x + WIDTH / 2, 2), round(y, 2)] for x, y in line]} for line in lines]
        items.append({"letter": letter, "contours": contours})
    text = ",\n".join(json.dumps(item, separators=(",", ":")) for item in items)
    SHAPES.write_text(f'{{"face":{WIDTH},"height":{HEIGHT},"items":[\n{text}\n]}}\n', encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
