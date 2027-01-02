# License

Split-Flap Calibrator
Copyright © 2026 Drew Ferguson (DrewFerg11 / DrewFergDesigns)

Except for the fonts below, everything in this repository is licensed under the **Creative Commons Attribution-NonCommercial-ShareAlike 4.0
International License** (CC BY-NC-SA 4.0), the same license as
[split-flap](https://github.com/DrewFerg11/split-flap). Full legal text:
[LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt) or
<https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode>.

SPDX-License-Identifier: CC-BY-NC-SA-4.0

Credit: **Split-Flap Calibrator by Drew Ferguson (DrewFerg11)**,
<https://github.com/DrewFerg11/split-flap-calibrator>, and state whether you made changes.

## Fonts

`src/split_flap_calibrator/fonts/` holds **League Gothic**, Copyright 2010
[The League Gothic Project Authors](https://github.com/theleagueof/league-gothic), licensed under the
[SIL Open Font License 1.1](src/split_flap_calibrator/fonts/league-gothic-OFL.txt). The file is the Latin subset that
Google Fonts serves, not modified:
<https://fonts.gstatic.com/s/leaguegothic/v13/qFdR35CBi4tvBz81xy7WG7ep-BQAY7Krj7feObpH_9ahg9U.woff2>

It also holds **Archivo**, Copyright 2020
[The Archivo Project Authors](https://github.com/Omnibus-Type/Archivo), under the
[same license](src/split_flap_calibrator/fonts/archivo-OFL.txt), also Google's Latin subset and not modified:
<https://fonts.gstatic.com/s/archivo/v25/k3kPo8UDI-1M0wlSV9XAw6lQkqWY8Q82sLydOxI.woff2>

## The displays it works with

[Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display) is a fork of
[jhoff/Split-Flap-Display](https://github.com/jhoff/Split-Flap-Display), and its hardware was designed by
[Morgan Manly](https://github.com/ManlyMorgan/Split-Flap-Display). The calibrator talks to its web API and contains none of its code.

It does contain the shapes of its letters: `src/split_flap_calibrator/split_flap_display/default-flaps.json` is adapted from the print
files of the 37 flaps, **Split-Flap-Display, © [Morgan Manly](https://github.com/ManlyMorgan/Split-Flap-Display)**,
licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Changes: only the outlines of the printed
letters were taken from the 3D files in `STL/Flaps`, both halves of each letter were put together, and points on straight lines were
left out. `tests/outline_flaps.py` does this.

## Commercial use

For commercial use, ask first by opening an issue at <https://github.com/DrewFerg11/split-flap/issues>.
