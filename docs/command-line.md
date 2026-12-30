# Calibrate from the command line

`sfcal` does the same measurements from a terminal, without Docker. It can also show the same web page.

**You need:** Python 3.11 or newer, and a webcam on the same computer.

## 1. Install it

```bash
git clone https://github.com/DrewFerg11/split-flap-calibrator.git
cd split-flap-calibrator
pip install .
```

Try it without a display first. Nothing real moves:

```bash
sfcal sim                                   # a simulated split-flap
sfcal sim --display Split-Flap-Display      # a simulated Split-Flap-Display
```

## 2. Aim the camera

Stand it on something solid, square to the display, with every module you want to calibrate in view. Then save one picture and look at
it:

```bash
sfcal look --camera 0       # saves runs/look.jpg on your computer. More cameras are 1, 2 and so on
```

If the white print looks washed out, or the brightness changes between pictures, fix the exposure with a number such as `--exposure -6`,
and use the same number in the commands below. Which numbers work depends on the camera and the system.

## 3. Calibrate

| Command | What it does |
|---|---|
| `sfcal measure` | Shows how far each module stops from the middle. Saves nothing |
| `sfcal check` | Measures, then looks at every flap. Saves nothing |
| `sfcal calibrate` | Measures, saves new settings, and looks again |
| `sfcal undo` | Puts the old settings back |

What to type after them depends on your display: [split-flap](split-flap.md#on-the-command-line) or
[Split-Flap-Display](split-flap-display.md#on-the-command-line).

## The web page without Docker

```bash
sfcal serve               # then open http://localhost:8080
sfcal serve --demo        # the same with a simulated display, no camera needed
```

From there it works as in [the Docker guide](docker.md#3-calibrate).
