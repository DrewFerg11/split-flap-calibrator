# Calibrate with Docker and your browser

The calibrator runs in a container and you use it as a web page. The browser takes the pictures, and the container reaches the display
over the network, so it needs no camera or USB port itself.

**You need:** a webcam and [Docker Desktop](https://www.docker.com/products/docker-desktop/) on the same computer, and the display on
your network.

## 1. Start it

```bash
docker run --detach --name split-flap-calibrator --stop-timeout 60 --publish 127.0.0.1:8080:8080 --volume split-flap-calibrator:/data ghcr.io/drewferg11/split-flap-calibrator
```

No display yet? Try a simulated one, where nothing real moves. If the real one is running, stop it first:

```bash
docker run --rm --publish 127.0.0.1:8080:8080 ghcr.io/drewferg11/split-flap-calibrator --demo
```

## 2. Get ready

Read what your display needs first: [split-flap](split-flap.md#before-you-start) or
[Split-Flap-Display](split-flap-display.md#before-you-start).

Stand the camera on something solid, square to the display, with every module you want to calibrate in view.

## 3. Calibrate

1. Open <http://localhost:8080>, click **Turn on the camera** and choose the right one.
2. Enter the same address that opens your display's own web page, and click **Connect**.
3. Choose the modules in view.
4. Select **Calibrate** and click **Start**. Keep the page in front and the camera still until the report appears.

**Calibrate** is the only one you need. It measures, saves new settings and proves them with pictures. The other two change nothing:

- **Measure** shows if the display needs calibrating.
- **Check every flap** measures too, and then also looks at every flap.

![The page when it is ready to start: the camera picture on the left, the modules and Calibrate on the right](images/ready.webp)

It turns every module once and watches the flaps fall. Then it saves new settings and proves them. For 16 modules that takes about 5
minutes.

![The page during a run, with the progress below the Start button](images/watching.webp)

## 4. Read the report

It shows how far off each module was, and what was changed. If a module couldn't be read, it says what to look for, and the module keeps
its old settings. **Undo the last calibration** puts the old settings back.

![The report: all 16 modules are fine, with a line for each](images/report.webp)

The pictures show a simulated Split-Flap-Display. With split-flap, some of the texts are different.

## Stop or update it

```bash
docker stop split-flap-calibrator
docker start split-flap-calibrator
```

Stopping it during a calibration takes up to a minute: settings that aren't proven yet are put back first.

To update it, get the new image and remove the old container, then run the first command again:

```bash
docker pull ghcr.io/drewferg11/split-flap-calibrator
docker stop split-flap-calibrator
docker rm split-flap-calibrator
```

Your flap list and the old settings are kept in the volume `split-flap-calibrator`, also when you stop or update it. The
[releases page](https://github.com/DrewFerg11/split-flap-calibrator/releases) lists what changed.

**To run the newest code instead,** clone this repository and start it there with `docker compose up --build --detach`. That one keeps
its settings in a volume of its own.

## On a home server

Browsers only allow the camera at `localhost` or over HTTPS. The page has no login, so it listens on this computer only.

To run it on another computer, put it behind an HTTPS proxy that passes the page's name on unchanged, only on a network you trust. Tell
the calibrator that name by adding it to the end of the `docker run` command, such as `--name calibrator.example`.
