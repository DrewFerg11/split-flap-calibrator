"""The camera for a Split-Flap-Display in its emulator: it draws the flaps that its drums really have up."""

import http.client
import json

from split_flap_calibrator.split_flap_display.sim import SimDisplay


class EmulatedCamera(SimDisplay):
    def __init__(self, port, host, token, **options):
        """port: where the emulator's control API can be reached. host: the address it thinks it has."""
        super().__init__(**options)
        self.port, self.headers = port, {"Host": host, "Authorization": f"Bearer {token}"}

    def look(self):
        """What the emulator knows about each module: {number: its state}."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request("GET", "/api/emu/state", headers=self.headers)
            modules = json.loads(connection.getresponse().read())["state"]["modules"]
        finally:
            connection.close()
        return dict(enumerate(modules, 1))

    def starts(self, number):
        """Where each letter of a module starts to show, steps after its magnet."""
        real = self.look()[number]["mechanics"]
        turn, flap = real["steps_per_rotation"], real["steps_per_rotation"] / len(self.letters)
        edge = real["magnet_position"] + (real["sensor_window"] if real["sensor_polarity"] == "active-low" else 0)
        return [(real["flap_offset"] + (i - 0.5) * flap - edge) % turn for i in range(len(self.letters))]

    def shows(self, number):
        place = self.state[number]["flap_position"] + 0.5  # whole numbers are the middle of a flap
        return int(place) % len(self.letters), place % 1

    def picture(self):
        self.state = self.look()
        return super().picture()
