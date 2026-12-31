"""Makes the pictures of the page in docs/images. Run it again when the page changes: python tests/film_page.py

It is the real page in Chrome, with a simulated display and a drawn camera picture. The waiting is cut short.
"""

import io
import tempfile
import threading
from functools import partial
from pathlib import Path

import cv2
from PIL import Image
from playwright.sync_api import sync_playwright

from flap_display import FlapDisplay
from split_flap_calibrator import server, web
from split_flap_calibrator.split_flap_display.sim import SimDisplay
from test_page import CAMERA

IMAGES = Path(__file__).parent.parent / "docs" / "images"
SHOWN = "192.168.1.21"  # the address that is typed in
WIDE, HIGH = 1280, 900
FRAMES = {"Finding": 8, "Watching": 26, "Proving": 20}  # how many to keep of each part of a run
NAMED = """navigator.mediaDevices.enumerateDevices = async () =>
  [{ kind: "videoinput", deviceId: "x", label: "Webcam" }]"""
CURSOR = """() => {
  const dot = document.body.appendChild(document.createElement("div"));
  dot.id = "cursor";
  dot.style = "position:fixed;left:640px;top:700px;width:22px;height:22px;margin:-11px;border-radius:50%;"
    + "background:#3f68a3cc;border:2px solid #fff;z-index:9;pointer-events:none";
}"""


def calibrate(page, picture):
    """Use the page as a person would. picture(name, milliseconds) is called whenever there is something to see."""

    def point(selector):
        box = page.locator(selector).bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.evaluate("([x, y]) => { cursor.style.left = x + 'px'; cursor.style.top = y + 'px'; }", [x, y])
        picture("point", 700)

    page.evaluate(CURSOR)
    picture("start", 900)
    point("#open-camera")
    page.click("#open-camera")
    page.wait_for_selector("#video:not([hidden])")
    page.wait_for_timeout(2500)  # it settles
    picture("camera", 900)
    point("#controller")
    for end in range(4, len(f"http://{SHOWN}") + 1, 3):
        page.fill("#controller", f"http://{SHOWN}"[:end])
        picture("typing", 90)
    page.fill("#controller", f"http://{SHOWN}")
    point("#connect button")
    page.click("#connect button")
    page.wait_for_selector("#start")
    for tile in page.locator(".tile input").all():
        tile.set_checked(True, force=True)
    page.evaluate("cursor.hidden = true")
    picture("ready", 1600)
    page.evaluate("cursor.hidden = false")
    point("#start")
    page.click("#start")
    page.evaluate("cursor.hidden = true")
    page.wait_for_selector("#stop:not([hidden])")
    while page.is_visible("#stop"):  # until the run ends, also when it fails
        picture(page.inner_text("#doing").split(":")[0].split(" ")[0], 110)
        page.wait_for_timeout(60)
    if page.is_hidden("#report"):
        raise SystemExit(f"The run failed: {page.inner_text('#message')}")
    picture("done", 1200)
    far = page.evaluate("report.getBoundingClientRect().top - 12")
    for step in range(1, 9):
        page.evaluate("y => scrollTo(0, y)", far * step / 8)
        picture("scroll", 70)
    picture("report", 4000)


def thinned(shots):
    """Keep only some of the pictures of the long parts, spread evenly."""
    kept = []
    for name in dict.fromkeys(name for name, _, _ in shots):
        some = [shot for shot in shots if shot[0] == name]
        count = min(FRAMES.get(name, len(some)), len(some))
        kept += [id(some[i * len(some) // count]) for i in range(count)]
    return [shot for shot in shots if id(shot) in kept]


def main():
    display = SimDisplay(noise=1, daylight=1)
    stand_in = FlapDisplay(display)
    server.DisplayBoard = partial(server.DisplayBoard, pace=1000)
    connect = web.Web._connect

    def reach(self):
        if self.host[0] == SHOWN:
            self.host = stand_in.server.server_address
        return connect(self)

    web.Web._connect = reach
    calibrator = server.make_server(server.Service(tempfile.mkdtemp()), port=0)
    threading.Thread(target=calibrator.serve_forever, daemon=True).start()

    def film(route):
        jpg = cv2.imencode(".jpg", cv2.resize(display.picture(), (1920, 898)), [cv2.IMWRITE_JPEG_QUALITY, 92])[1]
        route.fulfill(body=jpg.tobytes(), content_type="image/jpeg")

    shots = []
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome")
        page = chrome.new_page(viewport={"width": WIDE, "height": HIGH}, color_scheme="dark")
        page.add_init_script(CAMERA.replace("1037", "898") + ";" + NAMED)
        page.route("**/film.jpg", film)
        page.goto(f"http://localhost:{calibrator.server_address[1]}")
        page.wait_for_timeout(500)
        calibrate(page, lambda name, lasts: shots.append((name, lasts, page.screenshot())))
        chrome.close()
    IMAGES.mkdir(parents=True, exist_ok=True)
    kept = thinned(shots)
    first, *others = [Image.open(io.BytesIO(shot)).convert("RGB") for _, _, shot in kept]
    lasts = [milliseconds for _, milliseconds, _ in kept]
    first.save(
        IMAGES / "calibrate.webp", save_all=True, append_images=others, duration=lasts, loop=0, quality=70, method=4
    )
    for name in ("ready", "Watching", "report"):
        some = [shot for part, _, shot in kept if part == name]
        Image.open(io.BytesIO(some[len(some) // 2])).save(IMAGES / f"{name.lower()}.webp", quality=88, method=6)
    print(f"{len(kept)} of {len(shots)} pictures kept, {sum(lasts) / 1000:.0f} seconds")


if __name__ == "__main__":
    main()
