# Testing against the real firmware

[split-flap-emulator](https://github.com/DrewFerg11/split-flap-emulator) runs the real controller and module firmware on simulated
motors, encoders and drums. `tests/emulator` connects the calibrator to it. A camera is drawn: it looks up where each drum really
is and draws that flap, with the flaps fitted up to 1.5 flaps away from where the firmware expects them.

This tests the console commands, the module's moves, braking and homing, a jammed motor, and saving and undoing offsets. It doesn't
test real pictures, light, a webcam or a USB cable.

GitHub runs it on every pull request (`.github/workflows/ci-emulator.yml`). The emulator is a separate program under its own
license (GPL-2.0-only). Nothing of it is copied here.

## On your computer

On Linux, build the emulator as the workflow does. Then, in one terminal:

```bash
python3 tests/emulator/bridge.py <build>/shims/native/sfemu-native-wall <build>/shims/module/sfemu-module 1 1
```

and in another:

```bash
SFCAL_EMULATOR=localhost:5601 pytest tests/emulator
```

On Windows or macOS, run the bridge in a Linux container with `BRIDGE_HOST=0.0.0.0` and ports 5601 and 5602 published on
`127.0.0.1`. Without `SFCAL_EMULATOR` they are skipped.

## Split-Flap-Display

[Split-Flap-Display-Emulator](https://github.com/DrewFerg11/Split-Flap-Display-Emulator) does the same for the other display. It is
published as a container, which also builds the firmware. `serve_flap_display.py` runs in there and passes on the firmware's web page
and the emulator's control API. The camera is drawn from where the emulator says each drum really is. The motors, magnets and
sensors differ between modules, but the flaps are evenly spaced.

`.github/workflows/ci-emulator-flap-display.yml` has the commands, and they work the same with Docker on Windows or macOS. Without
`SFCAL_FLAP_DISPLAY` this test is skipped.
