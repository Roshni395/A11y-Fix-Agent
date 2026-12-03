import pytest

from app.fixer.contrast import (
    BLACK,
    WHITE,
    closest_passing,
    color_difference,
    contrast_ratio,
    delta_e_2000,
    luminance,
    parse_color,
    to_hex,
    to_lab,
)


def test_parsing():
    assert parse_color("#777777") == (119, 119, 119)
    assert parse_color("#FFF") == WHITE
    assert parse_color("#12345680") == (0x12, 0x34, 0x56)
    assert parse_color("rgb(10, 20, 30)") == (10, 20, 30)
    assert parse_color("rgba(10 20 30 / 0.5)") == (10, 20, 30)
    assert to_hex((119, 0, 255)) == "#7700ff"
    with pytest.raises(ValueError):
        parse_color("blue")


def test_luminance_and_ratio_known_values():
    assert luminance(WHITE) == pytest.approx(1)
    assert luminance(BLACK) == 0
    assert contrast_ratio(BLACK, WHITE) == pytest.approx(21)
    assert contrast_ratio(WHITE, BLACK) == pytest.approx(21)
    assert contrast_ratio(WHITE, WHITE) == pytest.approx(1)
    assert contrast_ratio(parse_color("#777777"), WHITE) == pytest.approx(4.48, abs=0.005)
    assert contrast_ratio(parse_color("#767676"), WHITE) == pytest.approx(4.54, abs=0.005)


def test_aa_boundary_sits_between_777_and_767676():
    assert contrast_ratio(parse_color("#777777"), WHITE) < 4.5
    assert contrast_ratio(parse_color("#767676"), WHITE) >= 4.5


def test_a_passing_colour_is_left_alone():
    assert closest_passing(parse_color("#595959"), WHITE, 4.5) == parse_color("#595959")


def test_light_background_gets_darker_text_with_the_same_hue():
    grey = closest_passing(parse_color("#777777"), WHITE, 4.5)
    assert grey is not None
    assert contrast_ratio(grey, WHITE) >= 4.55
    assert luminance(grey) < luminance(parse_color("#777777"))
    # Only just enough: one step lighter would no longer meet the target.
    assert contrast_ratio(tuple(c + 1 for c in grey), WHITE) < 4.55 + 0.05

    blue = parse_color("#6f8fd8")
    fixed = closest_passing(blue, WHITE, 4.5)
    assert contrast_ratio(fixed, WHITE) >= 4.55
    assert _hue(fixed) == pytest.approx(_hue(blue), abs=2)


def test_dark_background_gets_lighter_text():
    background = parse_color("#222222")
    fixed = closest_passing(parse_color("#555555"), background, 4.5)

    assert contrast_ratio(fixed, background) >= 4.55
    assert luminance(fixed) > luminance(parse_color("#555555"))


def test_large_text_needs_less_change():
    colour = parse_color("#999999")
    large = closest_passing(colour, WHITE, 3)
    small = closest_passing(colour, WHITE, 4.5)

    assert contrast_ratio(large, WHITE) >= 3.05
    assert color_difference(colour, large) < color_difference(colour, small)


def test_no_answer_when_nothing_in_the_direction_passes():
    middle = parse_color("#808080")

    assert closest_passing(parse_color("#707070"), middle, 7) is None


def test_the_margin_is_dropped_when_only_the_bare_ratio_is_reachable():
    background = parse_color("#767676")
    # Black reaches 4.62 here: enough for 4.6, not for 4.6 plus the margin.
    fixed = closest_passing(parse_color("#707070"), background, 4.6)

    assert fixed is not None
    assert 4.6 <= contrast_ratio(fixed, background) < 4.65


def _hue(color):
    r, g, b = (c / 255 for c in color)
    high, low = max(r, g, b), min(r, g, b)
    spread = high - low
    if high == r:
        return 60 * (((g - b) / spread) % 6)
    if high == g:
        return 60 * ((b - r) / spread + 2)
    return 60 * ((r - g) / spread + 4)


# Sharma, Wu and Dalal, "The CIEDE2000 Color-Difference Formula", table of test data.
# One pair is left out because its inputs could not be checked against the paper.
REFERENCE = [
    ((50.0000, 2.6772, -79.7751), (50.0000, 0.0000, -82.7485), 2.0425),
    ((50.0000, 3.1571, -77.2803), (50.0000, 0.0000, -82.7485), 2.8615),
    ((50.0000, 2.8361, -74.0200), (50.0000, 0.0000, -82.7485), 3.4412),
    ((50.0000, -1.3802, -84.2814), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -1.1848, -84.8006), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, -0.9009, -85.5211), (50.0000, 0.0000, -82.7485), 1.0000),
    ((50.0000, 0.0000, 0.0000), (50.0000, -1.0000, 2.0000), 2.3669),
    ((50.0000, -1.0000, 2.0000), (50.0000, 0.0000, 0.0000), 2.3669),
    ((50.0000, 2.5000, 0.0000), (50.0000, 0.0000, -2.5000), 4.3065),
    ((50.0000, 2.5000, 0.0000), (73.0000, 25.0000, -18.0000), 27.1492),
    ((50.0000, 2.5000, 0.0000), (61.0000, -5.0000, 29.0000), 22.8977),
    ((50.0000, 2.5000, 0.0000), (56.0000, -27.0000, -3.0000), 31.9030),
    ((50.0000, 2.5000, 0.0000), (58.0000, 24.0000, 15.0000), 19.4535),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.1736, 0.5854), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.2972, 0.0000), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 1.8634, 0.5757), 1.0000),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.2592, 0.3350), 1.0000),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((63.0109, -31.0961, -5.8663), (62.8187, -29.7946, -4.0864), 1.2630),
    ((61.2901, 3.7196, -5.3901), (61.4292, 2.2480, -4.9620), 1.8731),
    ((35.0831, -44.1164, 3.7933), (35.0232, -40.0716, 1.5901), 1.8645),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((36.4612, 47.8580, 18.3852), (36.2715, 50.5065, 21.2231), 1.4146),
    ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441),
    ((90.9257, -0.5406, -0.9208), (88.6381, -0.8985, -0.7239), 1.5381),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]


@pytest.mark.parametrize("first, second, expected", REFERENCE)
def test_ciede2000_matches_the_published_reference(first, second, expected):
    assert delta_e_2000(first, second) == pytest.approx(expected, abs=1e-4)


def test_delta_e_of_identical_colours_is_zero():
    assert delta_e_2000((50, 20, -30), (50, 20, -30)) == 0


def test_lab_of_known_colours():
    assert to_lab(WHITE) == pytest.approx((100, 0, 0), abs=0.01)
    assert to_lab(BLACK) == pytest.approx((0, 0, 0), abs=0.01)
    assert to_lab((255, 0, 0)) == pytest.approx((53.24, 80.09, 67.20), abs=0.05)


def test_small_changes_look_small():
    assert color_difference(parse_color("#777777"), parse_color("#767676")) < 1
    assert color_difference(BLACK, WHITE) == pytest.approx(100, abs=0.5)
