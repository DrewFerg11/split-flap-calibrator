# Running the calibrator

Docker is the easiest way. Python and an AI agent do the same measurements in another way.

## Docker

In this repository's folder, on the computer with the webcam:

```bash
docker compose up --build --detach     # start it, or update it after a git pull
docker compose down                    # stop it
```

Then open <http://localhost:8080>. The browser takes the pictures and the container reaches the display over the network, so it needs no
camera or USB port. Your flap list and the old settings are kept in the volume `data`, also when you stop or update it.

If a split-flap controller has an admin password, type it into the page when you connect.

## Python

With Python 3.11 or newer, in this repository's folder:

```bash
pip install .
sfcal serve               # the same page, at http://localhost:8080
sfcal look --camera 0     # one picture in runs/, to aim the camera for the commands below
```

`sfcal` can also measure, check, calibrate and undo from the terminal. The guides have the commands:
[split-flap](split-flap.md#on-the-command-line) and [Split-Flap-Display](split-flap-display.md#on-the-command-line).

## An AI agent

For an agent that can run commands on the computer with the webcam. Open this folder with it and ask it to calibrate your display. It
finds its instructions in [agents.md](agents.md).

The agent only runs the commands. The measuring is the same, and `sfcal` decides what is safe to save. If the agent looks at a camera
picture, that picture goes to the company behind it.

## A simulated display

Nothing real moves, and you need no camera:

```bash
sfcal serve --demo                                  # the page, with a simulated split-flap
sfcal serve --demo --display Split-Flap-Display     # or a simulated Split-Flap-Display
sfcal sim                                           # one measurement in the terminal
```

## On another computer

Browsers only allow the camera at `localhost` or over HTTPS. The page has no login, so it listens on this computer only.

To run it on a home server, put it behind an HTTPS proxy that passes the page's name on unchanged, only on a network you trust. Tell the
calibrator that name in `compose.yaml`, below `build: .`:

```yaml
    command: [--name, calibrator.example]
```

## What happens to pictures and settings

- **Pictures** are measured in memory and go nowhere else. Only `sfcal look` saves one, on your computer.
- **Measuring and checking** save nothing.
- **Calibrating** writes the old settings to a file first, so it can be undone. New settings that the pictures don't confirm are put
  back.
