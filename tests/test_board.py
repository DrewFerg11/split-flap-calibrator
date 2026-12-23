import pytest

from split_flap_calibrator.board import BoardError, SerialBoard, Settings, parse_status

LINE = "[3] move   flap  5.62  count  -12345  duty   40%  I   45 mA (peak 60)  hall -  enum 1\r\n"


class FakePort:
    in_waiting = 0

    def __init__(self, reply=b""):
        self.reply, self.sent = reply, []

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.sent.append(data)

    def read(self, size):
        reply, self.reply = self.reply, b""
        return reply


def board(reply=b"", may_save=False):
    result = SerialBoard.__new__(SerialBoard)
    result.port, result.may_save = FakePort(reply), may_save
    return result


class Console(FakePort):
    """Answers like the controller. lost: how many times saving goes wrong first."""

    def __init__(self, lost=0):
        super().__init__()
        self.foff, self.lost = 8142, lost

    def write(self, data):
        super().write(data)
        words = data.decode().split()
        if words[1] == "cfg":
            values = {"cpr": 10856, "flaps": 52, "lead": 23, "foff": self.foff}
            self.reply = "".join(f"  {name:<6} {value:>7}   help\r\n" for name, value in values.items()).encode()
        elif words[1] == "set" and self.lost:
            self.lost -= 1
            self.reply = b"[3] stored settings not fully pushed yet (bus errors): command not sent, try again\r\n"
        elif words[1] == "set":
            self.foff = int(words[3])
            self.reply = b"[3] idle   flap  5.62  count   12345  duty\r\n[3] saved\r\n"


def test_status_line():
    status = parse_status(LINE, 3)
    assert (status.idle, status.flap, status.count) == (False, 5.62, -12345)
    assert parse_status(LINE, 4) is None
    assert parse_status("[3] idle   not homed   count       0  duty    0%", 3).flap is None


def test_half_a_status_line_is_not_a_status():
    assert parse_status("[7] idle   flap  8.99  count   2", 7) is None  # the start of 23576


def test_settings():
    lines = ("cpr      10856   encoder counts per drum rev", "flaps       52   flaps", "lead        23   counts")
    reply = "".join(f"  {line}\r\n" for line in (*lines, "foff      8142   counts")).encode()
    assert board(reply).settings(1) == Settings(10856, 52, 8142)


@pytest.mark.parametrize(
    "command",
    ["1 set foff 3", "1 here 0", "1 cal", "1 save", "1 forget", "* home", "wifi forget", "1 go 20; 1 save",
     "1 s\n1 save", "1 fwerase confirm"],
)  # fmt: skip
def test_commands_that_change_settings_are_refused(command):
    subject = board()
    with pytest.raises(ValueError):
        subject.ask(command, 0)
    assert subject.port.sent == []


@pytest.mark.parametrize(("may_save", "name"), [(False, "foff"), (True, "cpr"), (True, "foff 1\n1 set cpr")])
def test_saving_needs_permission_and_a_known_setting(may_save, name):
    subject = board(may_save=may_save)
    with pytest.raises(ValueError):
        subject.save_setting(1, name, 3)
    assert subject.port.sent == []


def test_a_setting_is_saved_and_read_back():
    subject = board(may_save=True)
    subject.port = Console(lost=2)
    subject.save_setting(3, "foff", 8200)
    assert subject.port.foff == 8200 and subject.port.sent.count(b"3 set foff 8200\n") == 3
    assert subject.all_settings(3) == {"cpr": 10856, "flaps": 52, "lead": 23, "foff": 8200}


def test_a_setting_that_does_not_stick_is_an_error():
    subject = board(may_save=True)
    subject.port = Console(lost=9)
    with pytest.raises(BoardError, match="didn't save foff"):
        subject.save_setting(3, "foff", 8200)


def test_hardware_id():
    assert board(b"[3] fw 5  uid 0a1b2c3d-00000001-ffffffff\r\n").uid(3) == "0a1b2c3d-00000001-ffffffff"
    assert board(b"[3] no reply\r\n").uid(3, missing=None) is None
    with pytest.raises(BoardError):
        board(b"[3] fw 5  uid 0a1b2c3d-00000001-fffff").uid(3)  # cut off
