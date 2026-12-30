# split-flap-calibrator

Calibrates a split-flap display with a webcam: aim the camera, start it, and get every module stopping in the middle of the right
flap. No AI is needed: it compares pictures.

## Which display do you have?

It supports two projects with nearly the same name. They have different hardware and firmware, so each has its own guide:

| | [split-flap](https://github.com/DrewFerg11/split-flap) | [Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display) |
| --- | --- | --- |
| Modules | 52 flaps, with an encoder | 37 or 48 flaps with one letter each, no encoder |
| Display | any number of modules and one controller | up to 16 modules in one or two rows |
| What gets saved | one offset for each module | a stop for every letter |
| You also need | the app's flap list | nothing |
| **Guide** | **[docs/split-flap.md](docs/split-flap.md)** | **[docs/split-flap-display.md](docs/split-flap-display.md)** |

Not sure? Give the calibrator the display's address. It finds out which one it is before anything moves.

**Early development.** Measuring and checking worked on a real Split-Flap-Display. Calibrating works on simulated displays and with the
real firmware of both projects in an emulator, but hasn't been done on a real display with this code yet.

## Three ways to run it

**In the browser, with Docker.** On the computer with the webcam, in this folder:

```bash
docker compose up --build --detach
```

Open http://localhost:8080, turn on the camera, connect to the display, choose the modules in view and press Start. The browser
takes the pictures, so keep the page in front during a run. The container needs no camera or USB port. Your flap list and the old
settings stay in the volume `data`.

**On the command line,** with Python 3.11 or newer:

```bash
pip install .
sfcal sim                                   # a simulated split-flap, no hardware
sfcal sim --display Split-Flap-Display      # a simulated Split-Flap-Display
sfcal look --camera 0                       # one picture in runs/, to aim the camera
sfcal serve                                 # the same web page without Docker; --demo simulates a display
```

The guides have the commands for a real display.

**With an AI agent** that can run commands on the computer with the webcam. Open this folder with it and ask it to calibrate your
display: it finds its instructions in [docs/agents.md](docs/agents.md). It only runs the commands; the measuring is the same. If the
agent looks at a camera picture, that picture goes to the company behind it.

## Good to know

- **The camera** has to stand on something solid, square to the display, with every module you want to calibrate in view.
- **Measuring and checking save nothing.** Calibrating writes the old settings to a file first and can be undone. New settings that
  the pictures don't confirm are put back.
- **Pictures** are measured in memory and go nowhere else. Only `sfcal look` saves one, on your computer.
- **Browsers only allow the camera** at `localhost` or over HTTPS. The page has no login, so it listens on this computer only. On
  another computer, such as a home server, put it behind an HTTPS proxy that passes the page's name on unchanged, only on a network
  you trust, and tell the calibrator that name in `compose.yaml`, below `build: .`:

  ```yaml
      command: [--name, calibrator.example]
  ```

## Where it stands

| | split-flap | Split-Flap-Display |
| --- | --- | --- |
| Measure, check, calibrate, undo | written | written |
| Web page and Docker | written | written |
| Simulated, and real firmware in an emulator | tested | tested |
| A real display | the method was tested on nine modules, this code not yet | measure and check: 15 modules, every letter right |

[docs/design.md](docs/design.md) has how it works, what was learned on real hardware and the open questions.
[docs/emulator.md](docs/emulator.md) has how it is tested against the real firmware without a display.

## License

CC BY-NC-SA 4.0. See [LICENSE.md](LICENSE.md).
