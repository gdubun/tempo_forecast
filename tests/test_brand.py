"""Les visuels de brand/ respectent les contraintes du dépôt home-assistant/brands."""

import struct
from pathlib import Path

import pytest

BRAND = Path(__file__).parents[1] / "brand"


def png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} n'est pas un PNG"
    return struct.unpack(">II", header[16:24])


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_icons_are_square(name, size):
    assert png_size(BRAND / name) == (size, size)


@pytest.mark.parametrize(
    ("name", "low", "high"),
    [
        ("logo.png", 128, 256),
        ("dark_logo.png", 128, 256),
        ("logo@2x.png", 256, 512),
        ("dark_logo@2x.png", 256, 512),
    ],
)
def test_logos_shortest_side(name, low, high):
    assert low <= min(png_size(BRAND / name)) <= high
