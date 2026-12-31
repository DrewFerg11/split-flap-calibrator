"""The page in a real Chrome, with a simulated board. Needs Chrome and `pip install -e ".[dev,browser]"`."""

import json
import threading

import cv2
import pytest

from controller import Controller
from flap_display import FlapDisplay
from split_flap_calibrator.server import Service, make_server
from split_flap_calibrator.sim import WORDS, SimBoard
from split_flap_calibrator.split_flap_display.sim import SimDisplay

sync_api = pytest.importorskip("playwright.sync_api")

OLD = 8142
# A camera that films the simulated board. It remembers a wrong white balance, as a real webcam did, and like that one
# it can hold its exposure.
CAMERA = """(() => {
  const canvas = Object.assign(document.createElement("canvas"), { width: 1920, height: 1037 });
  const settings = { deviceId: "x", width: 1920, height: 1037, exposureMode: "manual", exposureTime: 20,
    whiteBalanceMode: "manual", colorTemperature: 2800 };
  const film = async () => {
    const reply = await fetch("/film.jpg");
    canvas.getContext("2d").drawImage(await createImageBitmap(await reply.blob()), 0, 0);
    setTimeout(film, 20);
  };
  window.camera = settings;
  navigator.mediaDevices.getUserMedia = async () => {
    film();
    const stream = canvas.captureStream(30), track = stream.getVideoTracks()[0];
    track.getSettings = () => ({ ...settings });
    track.getCapabilities = () => ({ exposureMode: ["continuous", "manual"], exposureTime: { min: 1, max: 5000 },
      whiteBalanceMode: ["continuous", "manual"], colorTemperature: { min: 2800, max: 6500 } });
    track.applyConstraints = async ({ advanced: [asked] }) => {
      Object.assign(settings, asked);
      if (settings.exposureMode === "continuous") settings.exposureTime = 156;
    };
    return stream;
  };
})()"""


@pytest.fixture(scope="module")
def chrome():
    with sync_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        yield browser
        browser.close()


@pytest.fixture
def visit(chrome, tmp_path):
    """Opens the page of a new calibrator. Any error in its script fails the test."""
    servers, errors = [], []
    page = chrome.new_page(viewport={"width": 1280, "height": 1000})
    page.set_default_timeout(15_000)
    page.on("pageerror", errors.append)

    def make(demo=None, film=None):
        server = make_server(Service(tmp_path / "data", demo), port=0)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if film:
            page.add_init_script(CAMERA)
            page.route("**/film.jpg", lambda route: route.fulfill(body=film(), content_type="image/jpeg"))
        page.goto(f"http://localhost:{server.server_address[1]}")
        return page

    yield make
    page.close()
    for server in servers:
        server.shutdown()
        server.server_close()
    assert not errors


def run(page, command, modules):
    page.wait_for_selector("#actions:not([hidden])")
    page.check(f"input[value={command}]")
    for tile in page.locator(".tile").all():
        tile.locator("input").set_checked(int(tile.get_attribute("data-address")) in modules, force=True)
    page.click("#start")
    page.wait_for_selector("#report:not([hidden])", timeout=90_000)
    return page.inner_text("#report")


def message(page, text):
    sync_api.expect(page.locator("#message")).to_contain_text(text, timeout=15_000)


def test_calibrate_and_undo(visit):
    board = SimBoard(0)
    page = visit(board)
    report = run(page, "calibrate", [7, 9])
    assert "All 2 modules are fine" in report and report.count("New offset saved") == 2
    assert OLD not in (board.saved[7]["foff"], board.saved[9]["foff"]) and board.saved[8]["foff"] == OLD
    page.click("#undo")
    message(page, "Module 9: offset back")
    assert board.saved[7]["foff"] == board.saved[9]["foff"] == OLD


def test_a_split_flap_display(visit):
    display = SimDisplay(columns=2)
    page = visit(display)
    report = run(page, "calibrate", [1, 2])
    assert page.inner_text("#project-name") == "Split-Flap-Display" and page.inner_text("#project-size") == "4 modules"
    assert page.get_attribute("#guide", "href").endswith("/docs/split-flap-display.md")
    assert "fixed text first" in page.inner_text("#actions") and "Pause updates" not in page.inner_text("#actions")
    assert not page.is_visible("#flaps")
    assert "All 2 modules are fine" in report and report.count("every letter is right") == 2
    assert "send the display a text" in report and "flap list" not in report
    assert page.inner_text("#off") == "Was off by up to" and report.count("Adjusted") == 2
    page.click("#undo")
    message(page, "Module 1: old stops back")
    assert display.calibration(1)["flaps"] == []


def test_another_address_has_to_be_connected_first(visit):
    controller, display = Controller(SimBoard(0)), FlapDisplay(SimDisplay(columns=2))
    try:
        page = visit()
        for url, name, guide in (
            (controller.url, "split-flap", "/split-flap.md"),
            (display.url, "Split-Flap-Display", "/split-flap-display.md"),
        ):
            page.fill("#controller", url)
            assert "Not connected" in page.inner_text("#project") and not page.is_visible("#guide")
            assert not page.is_visible("#start") and not page.is_visible("#flaps")
            assert not page.is_visible("#password-box")
            page.click("#connect button")
            page.wait_for_selector("#start")
            assert page.inner_text("#project-name") == name
            assert page.get_attribute("#guide", "href").endswith(guide)
            assert page.is_visible("#flaps") == page.is_visible("#password-box") == (name == "split-flap")

        # The answer from the old address comes when another one is already filled in.
        held = []
        page.route("**/api/connect", held.append)
        with page.expect_request("**/api/connect"):
            page.click("#connect button")
        page.fill("#controller", controller.url)
        held[0].continue_()
        message(page, "The address was changed meanwhile")
        assert "Not connected" in page.inner_text("#project") and not page.is_visible("#start")
    finally:
        controller.close()
        display.close()


def test_without_a_flap_list_no_module_is_called_fine(visit):
    board = SimBoard(0)
    board.demo_drums = list
    board.early |= {8: 1.0, 9: 0.4}  # module 8 stops in the middle of the wrong flap
    page = visit(board)
    report = run(page, "measure", [8, 9])
    assert "All 2 modules were measured. No settings were saved. Choose the flap list" in report
    assert "maybe not the right one" in report and "Calibrate it" in report and "fine" not in report.lower()
    assert page.locator(".tile[data-result=change]").count() == 2


def test_check_every_flap(visit):
    board = SimBoard(0)
    report = run(visit(board), "check", [8])
    assert report.count("52 checked") == 1 and "No settings were saved" in report


def test_the_camera_and_a_controller(visit, tmp_path):
    board = SimBoard(0)
    controller = Controller(board)

    def film():
        return cv2.imencode(".jpg", cv2.resize(board.picture(), (1920, 1037)), [cv2.IMWRITE_JPEG_QUALITY, 95])[
            1
        ].tobytes()

    def drum(words):
        return [{"kind": "blank"}] + [{"kind": "text", "text": word} for word in words]

    flaps = tmp_path / "flap-sets.json"
    flaps.write_text(json.dumps({"drums": {"name": drum(WORDS), "digit": drum(map(str, range(51)))}}), encoding="utf-8")
    try:
        page = visit(film=film)
        page.click("#open-camera")
        sync_api.expect(page.locator("#camera-note")).to_contain_text("Held still: exposure.")
        now = page.evaluate("camera")
        assert (now["exposureMode"], now["exposureTime"], now["whiteBalanceMode"]) == ("manual", 156, "continuous")

        assert "works with split-flap and Split-Flap-Display" in page.inner_text("#project")
        page.fill("#controller", "nonsense")
        page.click("#connect button")
        message(page, "isn't the address of a display")
        page.fill("#controller", controller.url)
        page.click("#connect button")
        page.wait_for_selector("#actions:not([hidden])")
        page.set_input_files("#list-file", str(flaps))
        page.click("#save-flaps")
        sync_api.expect(page.locator("#flaps-state")).to_contain_text("name, digit")
        report = run(page, "measure", [9])
        assert "Calibrate it" in report and "+1.4" in report
        assert board.saved[9]["foff"] == OLD
    finally:
        controller.close()
