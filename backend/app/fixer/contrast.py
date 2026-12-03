"""WCAG contrast maths and the closest text colour that passes, with no colour library."""

import math
import re

RGB = tuple[int, int, int]
Lab = tuple[float, float, float]

BLACK: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)
# Added to the required ratio so rounding to 8-bit colours cannot land just under it.
MARGIN = 0.05

HEX = re.compile(r"^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$", re.IGNORECASE)
FUNCTION = re.compile(r"^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", re.IGNORECASE)


def parse_color(text: str) -> RGB:
    """Parse #rgb, #rrggbb or rgb(r, g, b); any alpha is ignored."""
    text = text.strip()
    if match := HEX.match(text):
        digits = match.group(1)
        if len(digits) in (3, 4):
            digits = "".join(digit * 2 for digit in digits)
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
    if match := FUNCTION.match(text):
        r, g, b = (min(round(float(value)), 255) for value in match.groups())
        return r, g, b
    raise ValueError(f"Not a colour: {text!r}")


def to_hex(color: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def _linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color: RGB) -> float:
    r, g, b = (_linear(channel) for channel in color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: RGB, b: RGB) -> float:
    lighter, darker = sorted((luminance(a), luminance(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _to_hsl(color: RGB) -> tuple[float, float, float]:
    r, g, b = (channel / 255 for channel in color)
    high, low = max(r, g, b), min(r, g, b)
    lightness = (high + low) / 2
    if high == low:
        return 0.0, 0.0, lightness
    spread = high - low
    saturation = spread / (1 - abs(2 * lightness - 1))
    if high == r:
        hue = ((g - b) / spread) % 6
    elif high == g:
        hue = (b - r) / spread + 2
    else:
        hue = (r - g) / spread + 4
    return hue * 60, saturation, lightness


def _from_hsl(hue: float, saturation: float, lightness: float) -> RGB:
    chroma = (1 - abs(2 * lightness - 1)) * saturation
    second = chroma * (1 - abs((hue / 60) % 2 - 1))
    base = lightness - chroma / 2
    sector = int(hue // 60) % 6
    r, g, b = (
        (chroma, second, 0),
        (second, chroma, 0),
        (0, chroma, second),
        (0, second, chroma),
        (second, 0, chroma),
        (chroma, 0, second),
    )[sector]
    return tuple(min(max(round((value + base) * 255), 0), 255) for value in (r, g, b))


def closest_passing(
    foreground: RGB, background: RGB, required: float, margin: float = MARGIN
) -> RGB | None:
    """The nearest colour to the foreground, by lightness alone, that meets the ratio.

    The hue and saturation stay as they are. The text goes darker on a light background
    and lighter on a dark one. Returns None if no colour in that direction passes.
    """
    hue, saturation, start = _to_hsl(foreground)
    darker = contrast_ratio(BLACK, background) >= contrast_ratio(WHITE, background)
    end = 0.0 if darker else 1.0

    def at(step: float) -> RGB:
        return _from_hsl(hue, saturation, start + (end - start) * step)

    for target in (required + margin, required):
        if contrast_ratio(foreground, background) >= target:
            return foreground
        if contrast_ratio(at(1), background) < target:
            continue
        # Contrast only grows as the lightness moves towards the end, so bisect.
        low, high = 0.0, 1.0
        for _ in range(40):
            middle = (low + high) / 2
            if contrast_ratio(at(middle), background) >= target:
                high = middle
            else:
                low = middle
        return at(high)
    return None


def to_lab(color: RGB) -> Lab:
    r, g, b = (_linear(channel) for channel in color)
    x = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b

    def f(t: float) -> float:
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29

    fx, fy, fz = f(x / 0.95047), f(y), f(z / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e_2000(first: Lab, second: Lab) -> float:
    """CIEDE2000 colour difference, as in Sharma, Wu and Dalal (2005)."""
    l1, a1, b1 = first
    l2, a2, b2 = second
    mean_c = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(mean_c**7 / (mean_c**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1, c2 = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1 = math.degrees(math.atan2(b1, a1p)) % 360 if (a1p or b1) else 0.0
    h2 = math.degrees(math.atan2(b2, a2p)) % 360 if (a2p or b2) else 0.0

    d_l, d_c = l2 - l1, c2 - c1
    neutral = c1 * c2 == 0
    d_h = h2 - h1
    if neutral:
        d_h = 0.0
    elif d_h > 180:
        d_h -= 360
    elif d_h < -180:
        d_h += 360
    d_big_h = 2 * math.sqrt(c1 * c2) * math.sin(math.radians(d_h / 2))

    mean_l, mean_cp = (l1 + l2) / 2, (c1 + c2) / 2
    if neutral:
        mean_h = h1 + h2
    elif abs(h1 - h2) <= 180:
        mean_h = (h1 + h2) / 2
    elif h1 + h2 < 360:
        mean_h = (h1 + h2 + 360) / 2
    else:
        mean_h = (h1 + h2 - 360) / 2

    t = (
        1
        - 0.17 * math.cos(math.radians(mean_h - 30))
        + 0.24 * math.cos(math.radians(2 * mean_h))
        + 0.32 * math.cos(math.radians(3 * mean_h + 6))
        - 0.20 * math.cos(math.radians(4 * mean_h - 63))
    )
    d_theta = 30 * math.exp(-(((mean_h - 275) / 25) ** 2))
    r_c = 2 * math.sqrt(mean_cp**7 / (mean_cp**7 + 25**7))
    s_l = 1 + 0.015 * (mean_l - 50) ** 2 / math.sqrt(20 + (mean_l - 50) ** 2)
    s_c = 1 + 0.045 * mean_cp
    s_h = 1 + 0.015 * mean_cp * t
    r_t = -math.sin(math.radians(2 * d_theta)) * r_c

    lightness, chroma, hue = d_l / s_l, d_c / s_c, d_big_h / s_h
    return math.sqrt(lightness**2 + chroma**2 + hue**2 + r_t * chroma * hue)


def color_difference(old: RGB, new: RGB) -> float:
    return delta_e_2000(to_lab(old), to_lab(new))
