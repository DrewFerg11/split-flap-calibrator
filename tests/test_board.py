import pytest

from split_flap_calibrator.board import SerialBoard, Settings, parse_status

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


def board(reply=b""):
    result = SerialBoard.__new__(SerialBoard)
    result.port = FakePort(reply)
    return result


def test_status_line():
    status = parse_status(LINE, 3)
    assert (status.idle, status.flap, status.count) == (False, 5.62, -12345)
    assert parse_status(LINE, 4) is None
    assert parse_status("[3] idle   not homed   count       0  duty    0%", 3).flap is None


def test_half_a_status_line_is_not_a_status():
    assert parse_status("[7] idle   flap  8.99  count   2", 7) is None  # the start of 23576


def test_settings():
    reply = (
        b"  cpr      10856   encoder counts per drum rev\r\n  flaps       52   flaps\r\n  foff      8142   counts\r\n"
    )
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
