<div align="center">

# Split-Flap Calibrator

**Point a webcam at your split-flap display and press Start. Every module ends up stopping on the right flap.**

[Get started](#get-started) · [split-flap guide](docs/split-flap.md) · [Split-Flap-Display guide](docs/split-flap-display.md) · [How it works](docs/design.md) · [Discord](https://discord.gg/Bp3BUVTgJx)

[![latest release](https://img.shields.io/github/v/release/DrewFerg11/split-flap-calibrator?include_prereleases&sort=semver&label=release&color=3f68a3&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/releases)
[![tests](https://img.shields.io/github/actions/workflow/status/DrewFerg11/split-flap-calibrator/ci-test.yml?branch=main&label=tests&logo=github&logoColor=white&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/actions/workflows/ci-test.yml)
[![Docker image](https://img.shields.io/github/actions/workflow/status/DrewFerg11/split-flap-calibrator/ci-docker.yml?branch=main&label=Docker%20image&logo=docker&logoColor=white&labelColor=161616)](https://github.com/DrewFerg11/split-flap-calibrator/actions/workflows/ci-docker.yml)
[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-57606a?labelColor=161616)](LICENSE.md)

[![Works with split-flap](https://img.shields.io/badge/works%20with-split--flap-3f7d5e?labelColor=161616)](docs/split-flap.md)
[![Works with Split-Flap-Display, firmware v1.5.0 or newer](https://img.shields.io/badge/works%20with-Split--Flap--Display%20v1.5.0%2B-3f68a3?labelColor=161616)](docs/split-flap-display.md)

<!-- The demo goes here -->

</div>

No two split-flap modules are built exactly alike, so a new one often stops a little early, a little late, or on the wrong flap.
The calibrator turns each module, watches its flaps fall, and saves the settings that put every stop in the middle of its flap.

- **In your browser:** run one container, open a page, and use any webcam
- **All modules at once:** 15 modules took about 5 minutes on a real display
- **Checks its own work:** it looks at the flaps again after saving, and puts back what didn't work
- **Safe to try:** measuring saves nothing, and a calibration can be undone
- **No AI, no cloud:** it compares pictures on your own computer

## Which display do you have?

Two projects have nearly the same name. The calibrator works with both, and finds out which one it is when you connect.

| | [split-flap](https://github.com/DrewFerg11/split-flap) | [Split-Flap-Display](https://github.com/DrewFerg11/Split-Flap-Display) |
|---|---|---|
| Modules | 52 flaps, any number of modules | 37 or 48 flaps, up to 16 modules |
| You also need | The app's flap list | Firmware v1.5.0 or newer |
| It saves | One offset for each module | One stop for each letter |
| **Read first** | **[split-flap guide](docs/split-flap.md)** | **[Split-Flap-Display guide](docs/split-flap-display.md)** |

## Get started

You need a webcam and [Docker Desktop](https://www.docker.com/products/docker-desktop/) on the same computer.

1. **Start the calibrator:**

   ```bash
   docker run --detach --name split-flap-calibrator --stop-timeout 60 --publish 127.0.0.1:8080:8080 --volume split-flap-calibrator:/data ghcr.io/drewferg11/split-flap-calibrator
   ```

2. **Aim the camera.** Stand it on something solid, square to the display, with every module in view. Open
   <http://localhost:8080> and click **Turn on the camera**.
3. **Connect.** Enter the address where you open the display's own page.
4. **Calibrate.** Choose the modules in view, select **Calibrate** and click **Start**. Keep the page in front and the camera still
   until the report appears.

### Without Docker

These measure in the same way:

| Way | Good for |
|---|---|
| **[Python](docs/running.md#python)** | The same page, or commands in a terminal |
| **[An AI agent](docs/running.md#an-ai-agent)** | Letting an agent run those commands and explain the results |

No display yet? [Try a simulated one](docs/running.md#a-simulated-display).

## Project status

The project is in early development.

| Part | split-flap | Split-Flap-Display |
|---|---|---|
| Simulated display | Works | Works |
| Real firmware in an emulator | Works | Works |
| Real display | An earlier version of the method was tested on nine modules | Calibrated 15 modules with 37 flaps, in Docker. Not tried with 48 flaps |

## Learn more

| Page | What you'll find |
|---|---|
| [Running it](docs/running.md) | Docker, Python, an AI agent, a home server, and where your settings are kept |
| [How it works](docs/design.md) | The method, what was learned on real hardware, and open questions |
| [Testing](docs/emulator.md) | How it's tested against the real firmware without a display |

## License

Free to use, modify and share for noncommercial use under [CC BY-NC-SA 4.0](LICENSE.md). Commercial use needs permission. The fonts
have [their own license](LICENSE.md#fonts).
