# Calibrating Split-Flap-Display

For [Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display): up to 16 modules with one letter each. For the display with
an encoder in each module, see [split-flap.md](split-flap.md).

The flaps of a printed drum aren't evenly spaced, so one offset for a module can leave some letters right and others wrong. The
firmware can store a stop for every letter. This tool finds them by turning every drum once in small steps and watching each flap
fall. Modules it couldn't read get a second turn, which makes the run up to twice as long.

**It also reads the flaps.** It knows the shapes of the 37 default flaps, so it finds ones that are in the wrong place, there twice,
in back to front, or without print, and names them: "Flap E/F: this is the I/J flap" is the flap with the top of E on its front and
the bottom of F on its back. A wrong flap doesn't stop a calibration. After moving it, measure again. No flap list is needed.

**Flaps in another font** are calibrated all the same: the one blank flap tells which letter is which. But then it only checks that
each flap is in its place, counted from the blank one, not what is printed on it. The 11 extra characters of a 48-flap drum aren't
compared either.

**Used on two real displays so far,** through the web page, with and without Docker, and firmware v1.5.0 and v1.5.1. On one with 16
modules and 37 flaps, every letter was right afterwards. It took 5 to 20 minutes. On one with a single row, five of eight modules
were calibrated. The other three couldn't be read: they need motor repairs first. Not yet tried on a real display: drums with 48
flaps, and the command line.

## Before you start

- **Firmware with `/calibration` in its web API.** That starts with v1.5.0. With older firmware the calibrator says so and moves
  nothing.
- **Let the display show a fixed text,** not a clock, a date or several words. If it moves by itself during a run, the run stops.
- **Keep the picture still.** People walking by, lights, or another display that changes can be taken for a module. In the browser, also
  keep the page uncovered: behind another window it takes pictures much more slowly.
- **Avoid shine on the flaps.** A reflection can look like print, or hide it. Move the display or a lamp until it is gone.
- **Give it good Wi-Fi.** A run waits up to about a minute for an answer, then stops.
- **After changing its hardware settings,** such as the magnet position or the number of letters, restart the display first.

## In the browser

Start it as in [the Docker guide](docker.md), and enter the same address that opens your display's own web page.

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
