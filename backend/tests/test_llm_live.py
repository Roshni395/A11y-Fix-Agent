"""Calls the real Gemini API. Run with: pytest -m live"""

import struct
import zlib

import pytest
from pydantic import BaseModel

from app.config import Settings
from app.llm.gemini import GeminiProvider


class Colour(BaseModel):
    colour: str


def solid_png(red, green, blue, size=64):
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    rows = (b"\x00" + bytes((red, green, blue)) * size) * size
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


@pytest.mark.live
def test_gemini_reads_an_image():
    settings = Settings()
    if not settings.gemini_api_key:
        pytest.skip("GEMINI_API_KEY is not set")
    provider = GeminiProvider(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )

    response = provider.generate(
        "What is the main colour of this image? One lowercase word.",
        Colour,
        image=solid_png(220, 0, 0),
    )

    assert response.data.colour.lower() == "red"
    assert response.tokens > 0
