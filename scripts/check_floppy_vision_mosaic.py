#!/usr/bin/env python3
"""Check floppy mosaic stamps against retained original-game screenshots.

Usage: check_floppy_vision_mosaic.py PATH_TO_ORIGINAL_GLANCE_FRAMES
The original screenshots and game assets are not included in the repository.
"""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) != 2:
    raise SystemExit(__doc__)
frames = Path(sys.argv[1])
offsets = (0, 0x141, 1, 0x140)
# The original's raster boundary was recovered from each local capture. It
# depends on the observed emulator's CPU speed, not a universal frame clock.
observations = {
    750: (2, 3, 9475), 800: (2, 3, 10974), 850: (3, 0, 318), 900: (3, 0, 1796),
    950: (2, 3, 2858), 1000: (2, 3, 4354), 1050: (2, 3, 5773), 1100: (1, 2, 7277),
    1150: (1, 2, 8736), 1200: (1, 2, 10002), 1250: (1, 2, 11534), 1300: (0, 1, 632),
    1350: (0, 1, 2034), 1400: (0, 1, 3236), 1450: (0, 1, 4686),
}


def load(ms):
    image = Image.open(frames / f"glance-{ms:04d}.png").convert("RGB")
    if image.size != (320, 200):
        raise SystemExit(f"Unexpected capture dimensions: {image.size}")
    return image


images = {ms: load(ms) for ms in (1500, *observations)}
palette = {}
for image in images.values():
    for y in range(152):
        for x in range(320):
            rgb = image.getpixel((x, y))
            if rgb not in palette:
                if len(palette) == 256:
                    raise SystemExit("The capture has more than 256 colours")
                palette[rgb] = len(palette)


def encode(image):
    return bytes(palette[image.getpixel((x, y))] for y in range(152) for x in range(320))


with tempfile.TemporaryDirectory(prefix="dune-vision-mosaic-") as temp:
    binary = Path(temp) / "mosaic"
    subprocess.run(["c++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "third_party/scummvm/engines"),
                    str(ROOT / "tests/regression/floppy_mosaic_frame.cpp"), "-o", str(binary)], check=True)
    source = encode(images[1500])
    for ms, (previous, current, boundary) in observations.items():
        actual = subprocess.run([str(binary), "2", str(offsets[previous]), str(offsets[current]), str(boundary)],
                                input=source, capture_output=True, check=True).stdout
        expected = encode(images[ms])
        differences = sum(actual[y * 320 + x] != expected[y * 320 + x]
                          for y in range(152) for x in range(320)
                          if not (156 <= x < 172 and 78 <= y < 98))
        # A capture can interrupt the original's two writes within one block.
        if differences > 2:
            raise SystemExit(f"FAIL original frame at {ms} ms: {differences} pixels differ outside cursor")

    # Exercise both supported sizes with independent synthetic data and a
    # boundary that splits a row. This does not claim a native 4x4 capture.
    rng = random.Random(1992)
    source = bytes(rng.randrange(256) for _ in range(320 * 152))
    for size, previous, current, boundary in ((2, 0, 0x141, 5037), (4, 0x141, 0x3c2, 1527)):
        result = subprocess.run([str(binary), str(size), str(previous), str(current), str(boundary)],
                                input=source, capture_output=True, check=True).stdout
        columns = 320 // size
        for y in range(152):
            for x in range(320):
                block = (y // size) * columns + x // size
                offset = current if block < boundary else previous
                base = (y // size * size) * 320 + x // size * size
                if result[y * 320 + x] != source[base + offset]:
                    raise SystemExit(f"FAIL synthetic {size}x{size} stamp at ({x},{y})")

print(f"PASS: {len(observations)} original fine-mosaic frames and synthetic 2x2/4x4 boundaries")
