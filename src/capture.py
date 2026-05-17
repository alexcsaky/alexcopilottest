from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import mss
from PIL import Image

from src.config import Config


@dataclass(frozen=True)
class Capture:
    jpeg_bytes: bytes
    b64: str


def grab(cfg: Config) -> Capture:
    """Grab the primary monitor, downscale, JPEG-encode, return bytes + base64."""
    with mss.mss() as sct:
        mon = sct.monitors[1]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.rgb)

    longest = max(img.size)
    if longest > cfg.capture_downscale_max_px:
        scale = cfg.capture_downscale_max_px / longest
        new_size = (int(img.size[0] * scale), int(img.size[1] * scale))
        img = img.resize(new_size, Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=cfg.jpeg_quality, optimize=True)
    jpeg_bytes = buf.getvalue()
    return Capture(jpeg_bytes=jpeg_bytes, b64=base64.b64encode(jpeg_bytes).decode("ascii"))
