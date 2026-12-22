# split-flap-calibrator

Calibrates and checks a [split-flap](https://github.com/DrewFerg11/split-flap) display with a webcam: aim the camera, start
it, and get every module stopping in the middle of the right flap.

**Early development.** It finds the modules and measures them. The method was tested on a real nine-module display; this code has
so far run on a simulated board and on recordings from that test. It can't recognize flaps or save settings yet.

## Why

The motor's encoder makes a module repeatable, but each build ends up with its flaps in a slightly different place relative to
the home sensor. A module can stop early or late, or show the flap next to the right one. One setting per module, `foff`,
corrects it. This tool works that setting out by watching the flaps fall.

## Try it

```bash
pip install -e ".[dev]"
sfcal sim                                                   # a simulated board, no hardware
sfcal measure --port COM6 --camera 0 --modules 1-9          # a real one
```

For a real board: put the camera on something solid, square to the display and with every module in view, and turn on
**Pause updates** in the controller's web page. `measure` moves the drums and saves no settings.

Pictures are measured in memory on your computer. They aren't saved or sent anywhere.

## Roadmap

1. Find the modules and measure how far each stops from the middle: **written, next a run on a real display**
2. Recognize flaps from the app's flap list and artwork, then save offsets, with undo
3. Check all 52 flaps on every module: wrong, swapped, blank or stuck
4. A web page and a Docker image: pick a camera, press Start, read the report

[docs/design.md](docs/design.md) has how it works, what was learned on real hardware and the open questions.

## License

CC BY-NC-SA 4.0. See [LICENSE.md](LICENSE.md).
