# Calibrate with Docker and your browser

The calibrator runs in a container and you use it as a web page. The browser takes the pictures, and the container reaches the display
over the network, so it needs no camera or USB port itself.

**You need:** a webcam and [Docker Desktop](https://www.docker.com/products/docker-desktop/) on the same computer, and the display on
your network.

## 1. Start it

```bash
git clone https://github.com/DrewFerg11/split-flap-calibrator.git
cd split-flap-calibrator
docker compose up --build --detach
```

## 2. Get ready

Read what your display needs first: [split-flap](split-flap.md#before-you-start) or
[Split-Flap-Display](split-flap-display.md#before-you-start).

Stand the camera on something solid, square to the display, with every module you want to calibrate in view.

## 3. Calibrate

1. Open <http://localhost:8080>, click **Turn on the camera** and choose the right one.
2. Enter the address where you open the display's own page, and click **Connect**.
3. Choose the modules in view.
4. Select **Calibrate** and click **Start**. Keep the page in front and the camera still until the report appears.

**Measure** and **Check every flap** save nothing, if you only want to see how things are. **Undo the last calibration** puts the old
settings back.

## Stop or update it

```bash
docker compose down                                     # stop it
git pull && docker compose up --build --detach          # get the newest version
```

Your flap list and the old settings are kept in the volume `data`, also when you stop or update it.

## On a home server

Browsers only allow the camera at `localhost` or over HTTPS. The page has no login, so it listens on this computer only.

To run it on another computer, put it behind an HTTPS proxy that passes the page's name on unchanged, only on a network you trust. Tell
the calibrator that name in `compose.yaml`, below `build: .`:

```yaml
    command: [--name, calibrator.example]
```
