"""A webcam that only hands out pictures taken after they were asked for. It can lock the exposure."""

import sys
import threading
import time

import cv2


class CameraError(RuntimeError):
    pass


class Camera:
    def __init__(self, index, width=1920, height=1080, exposure=None, lag=0.25):
        self.lag = lag  # longer than the camera's own delay
        self.device = cv2.VideoCapture(index, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        self.device.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.device.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.device.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if exposure is not None:
            self.device.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
            self.device.set(cv2.CAP_PROP_EXPOSURE, exposure)
        if not self.device.isOpened():
            raise CameraError(f"camera {index} didn't open")
        # Drivers queue old pictures. Reading all the time keeps the newest one here.
        self.newest, self.running = (0.0, None), True
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        time.sleep(1.5)  # let the picture settle

    def _read(self):
        while self.running:
            ok, picture = self.device.read()
            if ok:
                self.newest = (time.monotonic(), picture)
            else:
                time.sleep(0.01)

    def picture(self):
        wanted = time.monotonic() + self.lag
        while self.newest[0] < wanted:
            if time.monotonic() > wanted + 3:
                raise CameraError("the camera stopped sending pictures")
            time.sleep(0.01)
        return self.newest[1].copy()

    def close(self):
        self.running = False
        self.reader.join(2)
        self.device.release()
