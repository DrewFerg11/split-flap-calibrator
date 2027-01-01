<div align="center">

# Split-Flap Calibrator

**Point a webcam at your split-flap display and press Start. Every module ends up stopping on the right flap.**

[Three ways to calibrate](#three-ways-to-calibrate) · [split-flap guide](docs/split-flap.md) · [Split-Flap-Display guide](docs/split-flap-display.md) · [How it works](docs/design.md) · [Discord](https://discord.gg/Bp3BUVTgJx)

<img src="docs/images/display.webp" width="850" alt="Left: a webcam on a desk watches a real display, whose 16 modules turn through the alphabet and the numbers. Right: the calibrator's page shows what the webcam sees and how far it is, and then marks all 16 modules as fine">

<sub>A real display and what the calibrator sees, much faster than real. The two sides are from two runs.</sub>

[![latest release](https://img.shields.io/github/v/release/DrewFerg11/split-flap-calibrator?include_prereleases&sort=semver&label=release&color=3f68a3&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/releases)
[![tests](https://img.shields.io/github/actions/workflow/status/DrewFerg11/split-flap-calibrator/ci-test.yml?branch=main&label=tests&logo=github&logoColor=white&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/actions/workflows/ci-test.yml)
[![Docker image](https://img.shields.io/github/actions/workflow/status/DrewFerg11/split-flap-calibrator/ci-docker.yml?branch=main&label=Docker%20image&logo=docker&logoColor=white&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/actions/workflows/ci-docker.yml)
[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-57606a?labelColor=161616)](LICENSE.md)

[![Works with split-flap](https://img.shields.io/badge/works%20with-split--flap-3f7d5e?labelColor=161616)](docs/split-flap.md)
[![Works with Split-Flap-Display, firmware v1.5.0 or newer](https://img.shields.io/badge/works%20with-Split--Flap--Display%20v1.5.0%2B-3f68a3?labelColor=161616)](docs/split-flap-display.md)

</div>

No two split-flap modules are built exactly alike, so a new one often stops a little early, a little late, or on the wrong flap.
The calibrator turns each module, watches its flaps fall, and saves the settings that put every stop in the middle of its flap.

- **Any webcam:** in your browser, from the command line, or with an AI agent
- **All modules at once:** 16 modules took 5 to 20 minutes on a real display
- **Checks its own work:** it looks at the flaps again after saving, and puts back what didn't work
- **Safe to try:** measuring saves nothing, and a calibration can be undone
- **No AI needed, no cloud:** it compares pictures on your own computer

## Which display do you have?

Two projects have nearly the same name. The calibrator works with both, and finds out which one it is when you connect.

| | [split-flap](https://github.com/DrewFerg11/split-flap) | [Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display) |
|---|---|---|
| Modules | 52 flaps, any number of modules | 37 or 48 flaps, up to 16 modules |
| You also need | The app's flap list | Firmware v1.5.0 or newer |
| It saves | One offset for each module | One stop for each letter |
| **Read first** | **[split-flap guide](docs/split-flap.md)** | **[Split-Flap-Display guide](docs/split-flap-display.md)** |

## Three ways to calibrate

They all measure in the same way. Pick the one that suits you:

| | What it does | Good for |
|---|---|---|
| **1. [Docker and your browser](docs/docker.md)** | Runs in a container. You use a web page, and the browser takes the pictures | Most people. Nothing else to install |
| **2. [Command line](docs/command-line.md)** | Runs with Python. You type the commands in a terminal | No Docker, or your own scripts |
| **3. [AI agent](docs/ai-agent.md)** | An agent types those commands for you and explains the results | People who already use a coding agent |

Each page has the steps from start to finish. For all three you need a webcam that can see the display.

<div align="center">

<img src="docs/images/calibrate.webp" width="850" alt="The web page: turn on the camera, connect to the display, press Start, and the report says that all 16 modules are fine">

<sub>The web page, here with a simulated display. The waiting is cut short.</sub>

</div>

## Project status

The project is in early development.

| Part | split-flap | Split-Flap-Display |
|---|---|---|
| Simulated display | ✅ Works | ✅ Works |
| Real firmware in an emulator | ✅ Works | ✅ Works |
| Real display | 🟡 Partly: an earlier version of the method was tested on nine modules | ✅ 37 flaps: calibrated all 16 modules of one display<br>🟡 On another, five of eight modules<br>🔲 48 flaps: not tried yet |

## Learn more

| Page | What you'll find |
|---|---|
| [split-flap guide](docs/split-flap.md) | What to prepare, and the commands |
| [Split-Flap-Display guide](docs/split-flap-display.md) | What to prepare, and the commands |
| [How it works](docs/design.md) | The method, what was learned on real hardware, and open questions |
| [Testing](docs/emulator.md) | How it's tested against the real firmware without a display |

## License

Free to use, modify and share for noncommercial use under [CC BY-NC-SA 4.0](LICENSE.md). Commercial use needs permission. The fonts
have [their own license](LICENSE.md#fonts).
