# Calibrating a display as an AI agent

For an agent that someone asked to calibrate or check their split-flap display. You run `sfcal` commands and explain the results.
`sfcal` does the measuring and decides what is safe to save. Don't judge offsets from pictures yourself.

There are two displays with nearly the same name: **split-flap** (52 flaps, a controller) and **Split-Flap-Display** (one letter on each
module, up to 16). Ask which one it is if that isn't clear. The rules, preparing and aiming are for both. For the commands of a
Split-Flap-Display, use [the section about it](#split-flap-display) instead of step 3.

## Rules

- **Ask before the first command that moves the display**, and again before `calibrate`, which saves settings.
- **Change settings only through `sfcal calibrate` and `sfcal undo`.** Don't write them through the controller's console or web API.
- **Ask before you open a picture.** It can show the room, and opening it may send it to the company that runs you. The person can
  look at the file instead. Never commit, upload or post pictures or the files in `backup/`.
- **Ask which camera to use** rather than trying them all: one may be a phone or face someone.
- **Don't cut a run short.** Give `calibrate` 40 minutes or run it in the background. If it was killed, run `sfcal undo`.
- **Report what the command printed.** If a module was left alone, say so and give the reason.

## 1. Prepare

`sfcal` needs Python 3.11 or newer, on the computer with the webcam. In this folder:

```bash
python -m venv .venv
.venv/bin/pip install .             # Windows: .venv\Scripts\pip install .
.venv/bin/sfcal sim                 # Windows: .venv\Scripts\sfcal sim
```

`sim` measures a simulated display. If it exits with 0, the installation works. Then ask the person for:

- **The controller:** its USB port, such as `COM6` or `/dev/ttyACM0`, or its address, such as `http://192.168.1.20`. A
  Split-Flap-Display only has an address.
- **The modules in view:** a range of addresses such as `1-9`. The controller's web page lists them.

And for split-flap only:

- **The flap list** of the app they use, such as split-flap's `applications/premier-league/flap-sets/flap-sets.json`.
- **Pause updates** turned on in the controller's web page, so its app doesn't move the flaps during a run.

If the controller has an admin password, let the person set `SFCAL_PASSWORD` themselves. Don't ask them to type it to you.

## 2. Aim the camera

```bash
sfcal look --camera 0 --exposure -6
```

This saves `runs/look.jpg` and doesn't touch the display. The camera has to stand on something solid, square to the display, with
every module in view and as large as possible. `--exposure` keeps the camera from adjusting itself during a run. The numbers depend
on the camera and the system: on Windows, -6 suited our webcam and -7 is darker. White print should be bright without burning out.

If the picture is dark, blurred or cut off, let the person move the camera or change the light, and look again.

## 3. Measure, check, calibrate

Use the same camera, exposure and modules each time, and go on only when the step before makes sense:

```bash
sfcal measure   --port COM6 --camera 0 --exposure -6 --modules 1-9 --flaps flap-sets.json
sfcal check     --port COM6 --camera 0 --exposure -6 --modules 1-9 --flaps flap-sets.json
sfcal calibrate --port COM6 --camera 0 --exposure -6 --modules 1-9 --flaps flap-sets.json
```

- `measure` says how many flaps each module stops early. Minus means late. It saves nothing.
- `check` measures and then looks at every flap. It saves nothing. A wrong, swapped or blank flap needs the person's hands.
- `calibrate` keeps the old settings in `backup/`, saves new offsets, measures again, and puts back what that doesn't confirm.

`calibrate` exits with 0 when every module is fine. `measure` and `check` exit with 0 when every module could be measured, also when
one is off or has wrong flaps: read the output.

To put the last calibration back, without moving anything:

```bash
sfcal undo --port COM6
```

## Split-Flap-Display

Ask the person to let the display show a fixed text, not a clock, a date or several words. Modules are counted from the top left, row
by row. No flap list is needed, because it knows the default flaps:

```bash
sfcal measure   --port http://192.168.1.21 --camera 0 --exposure -6 --modules 1-16
sfcal check     --port http://192.168.1.21 --camera 0 --exposure -6 --modules 1-16
sfcal calibrate --port http://192.168.1.21 --camera 0 --exposure -6 --modules 1-16
sfcal undo      --port http://192.168.1.21
```

- `measure` turns every drum once. It says how far each module stops from the middle and which letters come out wrong.
- `check` also stops at every letter and looks. Both save nothing, and exit with 0 when every module could be measured, also when
  letters are wrong: read the output.
- `calibrate` keeps the old stops in `backup/`, saves one for every letter, looks at every letter, and puts the old ones back on a
  module with a wrong letter. It exits with 0 when every module is fine.
- `module 1, flap E/F: this is the I/J flap` means a flap was put in the wrong place: tell the person. Calibrating works all the same,
  but `calibrate` then exits with 1. `Not the default flaps` means another font, so what is printed wasn't checked.
- Afterwards the letters are mixed up. Tell the person to send the display a text.

What can go wrong: `the display also moved by itself` means it was showing a clock or several words. `can't be calibrated yet: update
it` means the firmware is too old. `its magnet …` or `a turn took …` can mean something is stuck: ask the person to look.

## When something is off

- **`not found in the picture`:** the module didn't visibly change. Is it in view, is the number right, does it turn?
- **`no clean pair of drops`:** too dark, blurred, or the light or camera moved. Look again, then measure again.
- **`flaps not recognized`:** often the wrong flap list, or print that is burnt out or too small. `calibrate` leaves the module alone.
- **`stopped … short of flap` or `the drum slipped`:** something may be stuck. Don't repeat the run; ask the person to look.
- **`NOT PUT BACK`:** a module still has an unconfirmed offset. Fix the connection and run `sfcal undo`.

Repeat a failed run once at most without changing something first. If it fails the same way, tell the person what you saw.
