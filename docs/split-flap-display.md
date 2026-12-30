# Calibrating Split-Flap-Display

For [Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display): up to 16 modules with one letter each. For the display with
an encoder in each module, see [split-flap.md](split-flap.md).

The flaps of a printed drum aren't evenly spaced, so one offset for a module can leave some letters right and others wrong. The
firmware can store a stop for every letter. This tool finds them by turning every drum once in small steps and watching each flap
fall. It needs no flap list: the letters are always in the same order, so the one blank flap tells which is which.

**On a real display,** measuring and checking worked: 15 modules with 37 flaps, which were already calibrated in another way, and every
letter was found to be right. Calibrating and undo have only been done on simulated displays and with the real firmware in an emulator.

## Before you start

- **Firmware with `/calibration` in its web API.** That is on the project's `main` and not in a release yet. With older firmware the
  calibrator says so and moves nothing.
- **Let the display show a fixed text,** not a clock, a date or several words. If it moves by itself during a run, the run stops.
- **Give it good Wi-Fi.** A run waits up to about a minute for an answer, then stops.
- **After changing its hardware settings,** such as the magnet position or the number of letters, restart the display first.

## In the browser

Start it as the [README](../README.md#three-ways-to-run-it) says, and enter the address where you open the display's own page.

## On the command line

```bash
sfcal measure --port http://192.168.1.21 --camera 0 --modules 1-16
sfcal check --port http://192.168.1.21 --camera 0 --modules 1-16          # also stop at every letter and look at it
sfcal calibrate --port http://192.168.1.21 --camera 0 --modules 1-16      # save a stop for every letter, and prove it
sfcal undo --port http://192.168.1.21                                     # put the old stops back
```

- **Modules** are counted from the top left, row by row.
- `calibrate` writes the old stops to a file in `backup/` first. After saving, it stops at every letter and looks. A module with a
  wrong letter gets its old stops back.
- **Afterwards the letters are mixed up.** Send the display a text to clear them.
