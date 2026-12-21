#!/usr/bin/env python3
"""Compare 8x8 mosaic geometry with retained original dream-entry frames.

Usage: check_floppy_dream_mosaic.py PATH_TO_ORIGINAL_GRID_FRAMES
The screenshots, executable and game assets are not included in the repository.
The partial raster boundaries below were fitted from these same screenshots;
this comparison does not establish a timing model or another edition's output.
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
# Extracted from the retained driver's CS:2e96 table.
offsets = (0x3c3, 0x640, 0x505, 0x284, 0x3c0, 0x644, 0x280, 0x503,
           0x285, 0x643, 0x3c4, 0x645, 0x504, 0x283, 0x3c5, 0x502)
observations = {3300: (7, 198, 0), 3350: (4, 443, 0),
                3400: (1, 696, 16), 3450: (15, 186, 20)}


def load(ms):
    image = Image.open(frames / f'grid-{ms:04d}.png').convert('RGB')
    if image.size != (320, 200):
        raise SystemExit(f'Unexpected capture dimensions: {image.size}')
    return image


images = {ms: load(ms) for ms in (2900, *observations)}
palette = {}
for image in images.values():
    for y in range(152):
        for x in range(320):
            rgb = image.getpixel((x, y))
            if rgb not in palette:
                if len(palette) == 256:
                    raise SystemExit('The captures have more than 256 colours')
                palette[rgb] = len(palette)


def encode(image):
    return bytes(palette[image.getpixel((x, y))] for y in range(152) for x in range(320))


with tempfile.TemporaryDirectory(prefix='dune-dream-mosaic-') as temp:
    binary = Path(temp) / 'mosaic'
    subprocess.run(['c++', '-std=c++11', '-Wall', '-Wextra', '-Werror',
                    '-I', str(ROOT / 'third_party/scummvm/engines'),
                    str(ROOT / 'tests/regression/floppy_mosaic_frame.cpp'), '-o', str(binary)], check=True)
    source = encode(images[2900])
    for ms, (current, blocks, partial) in observations.items():
        actual = subprocess.run([str(binary), '8', str(offsets[(current - 1) % len(offsets)]),
                                 str(offsets[current]), str(blocks), str(partial)],
                                input=source, capture_output=True, check=True).stdout
        expected = encode(images[ms])
        differences = sum(actual[y * 320 + x] != expected[y * 320 + x]
                          for y in range(152) for x in range(320)
                          if not (140 <= x <= 180 and 132 <= y < 152))
        if differences:
            raise SystemExit(f'FAIL original 8x8 frame at {ms} ms: {differences} pixels differ outside cursor')

    # Independent synthetic input checks a prefix within one 8x8 block.
    rng = random.Random(1992)
    source = bytes(rng.randrange(256) for _ in range(320 * 152))
    previous, current, boundary, partial = 0x3c3, 0x640, 317, 37
    result = subprocess.run([str(binary), '8', str(previous), str(current), str(boundary), str(partial)],
                            input=source, capture_output=True, check=True).stdout
    for y in range(152):
        for x in range(320):
            block = (y // 8) * 40 + x // 8
            pixel = (y % 8) * 8 + x % 8
            offset = current if block < boundary or (block == boundary and pixel < partial) else previous
            base = (y // 8 * 8) * 320 + x // 8 * 8
            if result[y * 320 + x] != source[base + offset]:
                raise SystemExit(f'FAIL synthetic 8x8 partial stamp at ({x},{y})')

print(f'PASS: {len(observations)} original 8x8 frames and one synthetic partial-block boundary')
