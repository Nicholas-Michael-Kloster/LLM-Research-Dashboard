"""Clean-room Atelier coordinate mapping and Summagraphics SummaSketch serial tablet protocol.

Digested from the GEM research archive `cern-console/atelier.py` and `system/summa.py`
(derived from Digital Research `IMOUSE.A86` SummaSketch 961/1201/MM1812 tablet profiles).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

CANVAS_WIDTH = 960
CANVAS_HEIGHT = 640
REQUEST = 1
SAMPLE = 2
LOCATOR = 1
VALUATOR = 2
CHOICE = 3
STRING = 4


@dataclass(frozen=True)
class TabletProfile:
    name: str
    x_tenths_inch: int
    y_tenths_inch: int
    max_lpi: int
    swap_axes: bool = False


PROFILES: dict[str, TabletProfile] = {
    "mm961": TabletProfile("SummaSketch 961", 90, 60, 508, True),
    "mm1201": TabletProfile("SummaSketch 1201", 117, 117, 508),
    "mm1812": TabletProfile("Summa MM1812", 180, 120, 1016),
}


@dataclass(frozen=True)
class Rect:
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 1.0
    y1: float = 1.0

    def validate(self) -> "Rect":
        values = (self.x0, self.y0, self.x1, self.y1)
        if any(not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) for value in values):
            raise ValueError("Rectangle values must be finite numbers")
        if not all(0 <= value <= 1 for value in values):
            raise ValueError("Normalized rectangle values must be between 0 and 1")
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("Rectangle must have positive width and height")
        return self


def clamp_resolution(profile: TabletProfile, x_lpi: int, y_lpi: int) -> tuple[int, int]:
    if profile.max_lpi <= 0:
        raise ValueError("Tablet profile has no valid resolution")
    return max(1, min(int(x_lpi), profile.max_lpi)), max(1, min(int(y_lpi), profile.max_lpi))


def axis_lines(profile: TabletProfile, x_lpi: int, y_lpi: int) -> tuple[int, int]:
    x_lpi, y_lpi = clamp_resolution(profile, x_lpi, y_lpi)
    x_lines = x_lpi * profile.x_tenths_inch // 10
    y_lines = y_lpi * profile.y_tenths_inch // 10
    return (y_lines, x_lines) if profile.swap_axes else (x_lines, y_lines)


def map_point(
    x: float,
    y: float,
    work: Rect,
    screen: Rect,
    canvas_width: int = CANVAS_WIDTH,
    canvas_height: int = CANVAS_HEIGHT,
    aspect: str = "stretch",
    clip: bool = True,
) -> dict[str, Any]:
    work.validate()
    screen.validate()
    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError("Canvas dimensions must be positive")
    if aspect not in {"stretch", "preserve"}:
        raise ValueError("aspect must be stretch or preserve")
    u = (x - work.x0) / (work.x1 - work.x0)
    v = (y - work.y0) / (work.y1 - work.y0)
    inside = 0 <= u <= 1 and 0 <= v <= 1
    if clip:
        u = min(1.0, max(0.0, u))
        v = min(1.0, max(0.0, v))
    destination_x = screen.x0 * canvas_width
    destination_y = screen.y0 * canvas_height
    destination_width = (screen.x1 - screen.x0) * canvas_width
    destination_height = (screen.y1 - screen.y0) * canvas_height
    scale_x = destination_width / (work.x1 - work.x0)
    scale_y = destination_height / (work.y1 - work.y0)
    if aspect == "preserve":
        scale = min(scale_x, scale_y)
        drawn_width = (work.x1 - work.x0) * scale
        drawn_height = (work.y1 - work.y0) * scale
        destination_x += (destination_width - drawn_width) / 2
        destination_y += (destination_height - drawn_height) / 2
        scale_x = scale_y = scale
    mapped_x = destination_x + u * (work.x1 - work.x0) * scale_x
    mapped_y = destination_y + v * (work.y1 - work.y0) * scale_y
    if clip:
        mapped_x = min(canvas_width, max(0.0, mapped_x))
        mapped_y = min(canvas_height, max(0.0, mapped_y))
    return {
        "x": round(mapped_x, 6),
        "y": round(mapped_y, 6),
        "u": round(u, 6),
        "v": round(v, 6),
        "inside": inside,
        "scale_x": round(scale_x, 6),
        "scale_y": round(scale_y, 6),
    }


def snap_point(x: float, y: float, spacing: int, tool: str) -> tuple[float, float]:
    if spacing < 0:
        raise ValueError("Grid spacing cannot be negative")
    if tool == "sketch" or spacing == 0:
        return x, y
    return math.floor(x / spacing + 0.5) * spacing, math.floor(y / spacing + 0.5) * spacing


def shape_bounds(
    start: tuple[float, float],
    current: tuple[float, float],
    control: bool = False,
    shift: bool = False,
) -> tuple[float, float, float, float]:
    dx = current[0] - start[0]
    dy = current[1] - start[1]
    if control:
        extent = max(abs(dx), abs(dy))
        dx = math.copysign(extent, dx) if dx else extent
        dy = math.copysign(extent, dy) if dy else extent
    if shift:
        width, height = 2 * abs(dx), 2 * abs(dy)
        return start[0] - abs(dx), start[1] - abs(dy), width, height
    return min(start[0], start[0] + dx), min(start[1], start[1] + dy), abs(dx), abs(dy)


def snap_line(start: tuple[float, float], current: tuple[float, float], angle_degrees: float = 45.0) -> tuple[float, float]:
    if not 0 < angle_degrees <= 180:
        raise ValueError("Snap angle must be between 0 and 180 degrees")
    dx = current[0] - start[0]
    dy = current[1] - start[1]
    length = math.hypot(dx, dy)
    if length == 0:
        return current
    angle = math.atan2(dy, dx)
    increment = math.radians(angle_degrees)
    snapped = round(angle / increment) * increment
    return start[0] + length * math.cos(snapped), start[1] + length * math.sin(snapped)


class SummaFirmware:
    """In-memory Summagraphics 5-byte binary tablet packet emitter."""

    def __init__(self, profile: TabletProfile = PROFILES["mm1201"]) -> None:
        self.profile = profile
        self.buttons = 0
        self.streaming = False
        self.report_rate: int | None = None
        self.x_origin = 0
        self.y_origin = 0
        self.x_lpi = profile.max_lpi
        self.y_lpi = profile.max_lpi
        self.x, self.y = axis_lines(profile, self.x_lpi, self.y_lpi)
        self.x //= 2
        self.y //= 2
        self.pending: tuple[int, bytearray] | None = None

    def reset(self) -> None:
        self.streaming = False
        self.report_rate = None
        self.x_origin = 0
        self.y_origin = 0
        self.x_lpi = self.profile.max_lpi
        self.y_lpi = self.profile.max_lpi
        self.pending = None

    def packet(self) -> bytes:
        return bytes(
            (
                0x80 | (self.buttons & 0x07),
                self.x & 0x7F,
                (self.x >> 7) & 0x7F,
                self.y & 0x7F,
                (self.y >> 7) & 0x7F,
            )
        )

    def move(self, u: float, v: float, buttons: int | None = None) -> bytes:
        if not 0 <= u <= 1 or not 0 <= v <= 1:
            raise ValueError("Tablet coordinates must be normalized between 0 and 1")
        x_lines, y_lines = axis_lines(self.profile, self.x_lpi, self.y_lpi)
        self.x = min(x_lines, max(0, int(x_lines * u)))
        self.y = min(y_lines, max(0, int(y_lines * v)))
        if buttons is not None:
            self.buttons = buttons & 0x07
        return self.packet() if self.streaming else b""

    def feed(self, byte: int) -> bytes:
        if not 0 <= byte <= 255:
            raise ValueError("Serial input must be one byte")
        if self.pending:
            command, data = self.pending
            data.append(byte)
            needed = 1 if command == 0x53 else 4
            if len(data) < needed:
                return b""
            self.pending = None
            if command == 0x53:
                self.report_rate = data[0]
            else:
                self.x_lpi = max(1, min(data[0] | (data[1] << 8), self.profile.max_lpi))
                self.y_lpi = max(1, min(data[2] | (data[3] << 8), self.profile.max_lpi))
            return b""
        if byte == 0x00:
            self.reset()
            return b""
        if byte in (0x53, 0x72):
            self.pending = (byte, bytearray())
            return b""
        if byte in (0x62, 0x63):
            self.x_origin = self.y_origin = 0
            return b""
        if byte == 0x40:
            self.streaming = True
            return self.packet()
        return b""


class SummaPacketDecoder:
    """5-byte Summagraphics tablet packet parser with resynchronization."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[dict[str, int]]:
        self.buffer.extend(data)
        packets: list[dict[str, int]] = []
        while len(self.buffer) >= 5:
            if self.buffer[0] & 0xC0 != 0x80:
                del self.buffer[0]
                continue
            if any(byte & 0x80 for byte in self.buffer[1:5]):
                del self.buffer[0]
                continue
            first, x_low, x_high, y_low, y_high = self.buffer[:5]
            del self.buffer[:5]
            packets.append(
                {
                    "buttons": first & 0x07,
                    "x": x_low | (x_high << 7),
                    "y": y_low | (y_high << 7),
                }
            )
        return packets
