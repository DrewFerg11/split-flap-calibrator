# split-flap-calibrator

Calibrates and checks a [split-flap](https://github.com/DrewFerg11/split-flap) display with a webcam: aim the camera, start
it, and get every module stopping in the middle of the right flap.

**Early development.** It finds the modules and measures them. The method was tested on a real nine-module display; this code has
so far run on a simulated board and on recordings from that test.

**Two displays have nearly the same name.** This tool is for [split-flap](https://github.com/DrewFerg11/split-flap): many
modules with an encoder, 52 flaps each. Support for
[Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display), with up to 16 modules and one letter on each, is being
added: see [below](#split-flap-display). Everything else on this page is about split-flap.

## Why

The motor's encoder makes a module repeatable, but each build ends up with its flaps in a slightly different place relative to
the home sensor. A module can stop early or late, or show the flap next to the right one. One setting per module, `foff`,
corrects it. This tool works that setting out by watching the flaps fall.

## Try it

```bash
pip install -e ".[dev]"
sfcal sim                                                   # a simulated board, no hardware
sfcal look --camera 0                                       # one picture in runs/, to aim the camera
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

### With an AI agent

An agent that can run commands on the computer with the webcam can do all of this for you. Open this folder with it and ask it to
calibrate your display: it finds its instructions in [docs/agents.md](docs/agents.md). It only runs the commands above; the measuring
is the same and needs no AI. If the agent looks at a camera picture, that picture goes to the company behind it.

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

Pictures are measured in memory by `sfcal` and go nowhere else. Only `sfcal look` saves one, on your computer.

## Split-Flap-Display

**In progress:** `sfcal` can measure, check and calibrate one, but so far only a simulated display and the real firmware in an
emulator. It has not been used on a real display yet, and the web page can't do it yet.

It needs firmware with `/calibration` in its web API, which is on that project's `main` and not in a release yet. Let the display
show a fixed text first, not a clock or a date, and put it in view of the camera like any other. Then:

```bash
sfcal sim --display Split-Flap-Display                                    # a simulated one, no hardware
sfcal measure --port http://192.168.1.21 --camera 0 --modules 1-16        # a real one, counted from the top left
sfcal check --port http://192.168.1.21 --camera 0 --modules 1-16          # also stop at every letter and look at it
sfcal calibrate --port http://192.168.1.21 --camera 0 --modules 1-16      # save a stop for every letter, and prove it
sfcal undo --port http://192.168.1.21                                     # put the old stops back
```

It turns every drum once in small steps and finds where each of its 37 or 48 flaps falls. No flap list is needed: the order of the
letters is fixed, so the one blank flap tells which is which. Only `calibrate` and `undo` save settings. The old ones go to a file
in `backup/` first, and a module that doesn't show every letter right afterwards gets them back.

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
