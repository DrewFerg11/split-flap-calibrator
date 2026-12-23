# split-flap-calibrator

Calibrates and checks a [split-flap](https://github.com/DrewFerg11/split-flap) display with a webcam: aim the camera, start
it, and get every module stopping in the middle of the right flap.

**Early development.** It finds the modules and measures them. The method was tested on a real nine-module display; this code has
so far run on a simulated board and on recordings from that test.

## Why

The motor's encoder makes a module repeatable, but each build ends up with its flaps in a slightly different place relative to
the home sensor. A module can stop early or late, or show the flap next to the right one. One setting per module, `foff`,
corrects it. This tool works that setting out by watching the flaps fall.

## Try it

```bash
pip install -e ".[dev]"
sfcal sim                                                   # a simulated board, no hardware
sfcal measure --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json          # a real one
sfcal check --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json            # and look at every flap
sfcal calibrate --port COM6 --camera 0 --modules 1-9 --flaps flap-sets.json        # and save new offsets
sfcal undo --port COM6                                                             # put the old offsets back
sfcal serve                                                 # the same as a web page, or --demo for a simulated board
```

`--flaps` is the app's flap list, such as split-flap's `applications/premier-league/flap-sets/flap-sets.json`. Without it a module
that is a whole flap off looks right. To check icons and arrows too, add the outlines they were printed from, one file for each
drum: `--outlines digit=digits.json`.

`measure` also lists flaps that look wrong among those it photographs, up to nine on each module: blank, swapped or not like the
artwork. `check` goes on to look at all of them, which takes one more turn of the drums, or two if something looks wrong.

`--port` also takes the controller's address, such as `http://192.168.1.20`, so no USB cable is needed. That needs a controller with
the nudge in its web API (split-flap after controller v0.1.0-rc.7), and modules with firmware from the same time or later keep
their brake lead. If the controller has an admin password, put it in the environment variable `SFCAL_PASSWORD`. The
controller has no HTTPS, so commands carry that password unencrypted, as its own web page does: use a network you trust.

For a real board: put the camera on something solid, square to the display and with every module in view, and turn on
**Pause updates** in the controller's web page. `measure` and `check` move the drums and save no settings.

`calibrate` writes the old settings to a file in `backup/` first, saves new offsets, and measures again. An offset that the second
measurement doesn't confirm is put back, and modules it isn't sure about are left alone.

### Web page

`sfcal serve`, then open http://localhost:8080: turn on the camera, connect to the controller, choose the modules in view and press
Start. The browser takes the pictures, so keep the page in front during a run. It reaches the controller over the network only. The
flap list and the old settings are kept in `sfcal-data/`.

Browsers only allow the camera at `localhost` or over HTTPS. The page has no login, so it listens on this computer only. To open it
by another name behind an HTTPS proxy, use `--host` and `--name`, and only on a network you trust.

The same page in Docker, on the computer with the webcam:

```bash
docker compose up --build --detach
```

The container needs no camera or USB port: the browser takes the pictures, and the controller is reached over the network. The flap
list and the old settings stay in the volume `data`.

On another computer, such as a home server, the page needs HTTPS for the camera, so put it behind an HTTPS proxy that passes the
page's name on unchanged. Tell the calibrator that name in `compose.yaml`, below `build: .`:

```yaml
    command: [--name, calibrator.example]
```

Pictures are measured in memory by `sfcal` and aren't saved. They go nowhere else.

## Roadmap

1. Find the modules, recognize their flaps and measure how far each stops from the middle: **written, next a run on a real
   display**
2. Check all 52 flaps on every module: wrong, swapped, blank or stuck: **written, not yet run on a real display**
3. Save offsets, with undo: **written, not yet run on a real display**
4. A web page: pick a camera, press Start, read the report: **written, not yet used with a real camera or display**
5. A Docker image: **written, not yet used with a real controller**

[docs/design.md](docs/design.md) has how it works, what was learned on real hardware and the open questions.
[docs/emulator.md](docs/emulator.md) has how it is tested against the real firmware without a display.

## License

CC BY-NC-SA 4.0. See [LICENSE.md](LICENSE.md).
