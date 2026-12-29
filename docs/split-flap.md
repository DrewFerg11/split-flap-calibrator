# Calibrating split-flap

For [split-flap](https://github.com/DrewFerg11/split-flap): modules with an encoder and 52 flaps. For the display with one letter on
each module, see [split-flap-display.md](split-flap-display.md).

The motor's encoder makes a module repeatable, but each build ends up with its flaps in a slightly different place relative to
the home sensor. A module can stop early or late, or show the flap next to the right one. One setting per module, `foff`,
corrects it. This tool works that setting out by watching the flaps fall.

## Before you start

- **Turn on Pause updates** in the controller's web page, so its app doesn't move the flaps.
- **Have the app's flap list ready,** such as split-flap's `applications/premier-league/flap-sets/flap-sets.json`. Without it a module
  that is a whole flap off looks right. To check icons and arrows too, add the outlines they were printed from, one file for each
  drum.
- **Over the network** the controller needs the nudge in its web API (split-flap after controller v0.1.0-rc.7), and modules with
  firmware from the same time or later keep their brake lead. The web page always uses the network. The command line can use USB
  instead.

## In the browser

Start it as the [README](../README.md#three-ways-to-run-it) says, enter the controller's address, and choose the flap list once: it is
kept.

## On the command line

```bash
sfcal measure --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json
sfcal check --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json            # and look at every flap
sfcal calibrate --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json        # and save new offsets
sfcal undo --port COM6                                                             # put the old offsets back
```

- `--port` is the controller's USB port or its address, such as `http://192.168.1.20`.
- `--outlines digit=digits.json` adds the outlines of a drum.
- `measure` also lists flaps that look wrong among those it photographs, up to nine on each module: blank, swapped or not like the
  artwork. `check` goes on to look at all of them, which takes one more turn of the drums, or two if something looks wrong.
- `calibrate` writes the old settings to a file in `backup/` first, saves new offsets, and measures again. An offset that the second
  measurement doesn't confirm is put back, and modules it isn't sure about are left alone.

If the controller has an admin password, put it in the environment variable `SFCAL_PASSWORD`, or enter it on the page. The controller
has no HTTPS, so commands carry that password unencrypted, as its own web page does: use a network you trust.
