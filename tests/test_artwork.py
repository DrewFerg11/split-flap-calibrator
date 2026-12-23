import json

import numpy as np
import pytest

from split_flap_calibrator.artwork import DETAIL, HALF, ArtworkError, load_drums, make_drums


def size(art):
    """Width and height of the print, mm."""
    y, x = np.nonzero(art > 127)
    return (x.max() - x.min() + 1) / DETAIL, (y.max() - y.min() + 1) / DETAIL


def draw(item, name="digit"):
    return make_drums({name: [item]})[0].flaps[0]


def test_text_has_the_height_and_width_it_is_printed_with():
    zero = draw({"kind": "text", "text": "0"}).prints
    assert size(zero[38.0])[1] == pytest.approx(38.0, abs=0.4)
    assert size(zero[32.7])[1] == pytest.approx(32.7, abs=0.4)
    assert size(draw({"kind": "text", "text": "23"}).prints[38.0])[0] == pytest.approx(26.6, abs=0.4)
    long = draw({"kind": "text", "text": "CONFERENCE LEAGUE"}, "name").prints[38.0]
    assert size(long) == (pytest.approx(187.7, abs=0.4), pytest.approx(38.0, abs=0.4))


def test_blank_color_and_divider():
    assert not draw({"kind": "blank"}).prints[38.0].any()
    assert not draw({"kind": "open"}).prints[38.0].any()
    assert draw({"kind": "colour", "colour": "red", "label": "red"}).prints[38.0].all()
    assert size(draw({"kind": "divider"}).prints[38.0]) == (33.0, 10.0)


def test_icons_and_arrows_have_no_artwork_without_outlines():
    trophy = draw({"kind": "symbol", "symbol": "trophy"})
    assert (trophy.label, trophy.prints) == ("trophy", {})
    assert draw({"kind": "text", "text": "↑"}).prints == {}


@pytest.mark.parametrize("text", ["", "  ", "Ł", "GO →"])
def test_text_the_font_cannot_show_has_no_artwork(text):
    assert draw({"kind": "text", "text": text}, "name").prints == {}
    assert draw({"kind": "text", "text": "ATLÉTICO"}, "name").prints


def test_outlines_replace_the_drawing(tmp_path):
    flaps = [{"kind": "symbol", "symbol": "ring"}, {"kind": "text", "text": "−5"}]
    (tmp_path / "list.json").write_text(json.dumps({"drums": {"digit": flaps}}, ensure_ascii=False), "utf-8")
    square = [[6.4, 10], [26.4, 10], [26.4, -10], [6.4, -10]]
    hole = [[11.4, 5], [21.4, 5], [21.4, -5], [11.4, -5]]
    items = [
        {"name": "RING", "contours": [{"pts": square}, {"pts": hole}]},
        {"name": "-5", "contours": [{"pts": square}]},
    ]
    (tmp_path / "digit.json").write_text(json.dumps({"face": 32.8, "height": 38.0, "items": items}))

    drum = load_drums(tmp_path / "list.json", {"digit": tmp_path / "digit.json"})[0]
    ring = drum.flaps[0].prints[38.0]
    assert size(ring) == (pytest.approx(20, abs=0.4), pytest.approx(20, abs=0.4))
    assert ring[round(HALF * DETAIL), ring.shape[1] // 2] == 0  # the hole
    assert (ring > 127).mean() * 38 * 33 == pytest.approx(300, rel=0.05)  # mm2
    assert drum.flaps[1].label == "−5"
    assert (drum.flaps[1].prints[38.0] == drum.flaps[0].prints[38.0]).mean() > 0.8  # the outline, not the text
    assert size(drum.flaps[1].prints[32.7])[1] == pytest.approx(32, abs=1)  # still drawn at the other height


@pytest.mark.parametrize(
    ("item", "lines"), [({"kind": "text", "text": "5"}, []), ({"kind": "blank"}, [[[0, 0], [9, 0], [9, 9]]])]
)
def test_outlines_of_another_drum_are_refused(item, lines, tmp_path):
    items = [{"contours": [{"pts": line} for line in lines]}]
    (tmp_path / "digit.json").write_text(json.dumps({"face": 32.8, "height": 38.0, "items": items}))
    with pytest.raises(ArtworkError, match="flap 0 .* blank in only one"):
        make_drums({"digit": [item]}, {"digit": tmp_path / "digit.json"})


@pytest.mark.parametrize(
    "content", ["not json", "[]", "{}", '{"face": 33, "height": 38, "items": [{"contours": [5]}]}']
)
def test_outlines_with_the_wrong_shape_name_the_file(content, tmp_path):
    (tmp_path / "lines.json").write_text(content)
    with pytest.raises(ArtworkError, match="lines.json doesn't have the expected shape"):
        make_drums({"digit": [{"kind": "blank"}]}, {"digit": tmp_path / "lines.json"})


def test_lists_that_cannot_be_used(tmp_path):
    blank = {"digit": [{"kind": "blank"}]}
    with pytest.raises(ArtworkError, match="no such drum"):
        make_drums(blank, {"digits": "x.json"})
    with pytest.raises(ArtworkError, match="how wide"):
        make_drums({"clock": [{"kind": "blank"}]})
    (tmp_path / "two.json").write_text(json.dumps({"face": 33, "height": 38, "items": [{}, {}]}))
    with pytest.raises(ArtworkError, match="1 flaps in the list, 2"):
        make_drums(blank, {"digit": tmp_path / "two.json"})
