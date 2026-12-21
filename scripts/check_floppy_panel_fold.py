#!/usr/bin/env python3
"""Compare floppy panel fold code with locally retained original frames.

Usage: check_floppy_panel_fold.py PATH_TO_CAPTURE_FRAMES [ENGINE_REPLAY_DIR]
The original screenshots are not included in the repository.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) not in (2, 3):
    raise SystemExit(__doc__)
frames = Path(sys.argv[1])
observations = {200: 17, 230: 16, 260: 15, 300: 14, 340: 12, 380: 11, 420: 9,
                460: 8, 500: 7, 540: 5, 580: 4, 620: 2, 660: 1, 700: 0}


def load(ms):
    return Image.open(frames / f"fold-{ms:04d}.png").convert("RGB")


images = {ms: load(ms) for ms in (165, 750, *observations)}
middle = images[420]
palette = {middle.getpixel((92, 159)): 0xfe, middle.getpixel((92, 175)): 0x08,
           middle.getpixel((93, 175)): 0xf2}
if len(palette) != 3:
    raise SystemExit("The capture does not show the expected three-color fold midpoint")
for image in images.values():
    for y in range(159, 200):
        for x in range(92, 228):
            rgb = image.getpixel((x, y))
            if rgb not in palette:
                used = set(palette.values())
                palette[rgb] = next(i for i in range(256) if i not in used)


def encode(image):
    data = bytearray(320 * 200)
    for y in range(159, 200):
        for x in range(92, 228):
            data[y * 320 + x] = palette[image.getpixel((x, y))]
    return bytes(data)


with tempfile.TemporaryDirectory(prefix="dune-panel-fold-") as temp:
    binary = Path(temp) / "panel-fold"
    subprocess.run(["c++", "-std=c++11", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "third_party/scummvm/engines"),
                    str(ROOT / "tests/regression/panel_fold_frame.cpp"), "-o", str(binary)], check=True)
    output = subprocess.run([str(binary)], input=encode(images[165]) + encode(images[750]),
                            capture_output=True, check=True).stdout

size = 320 * 200
assert len(output) == 18 * size, len(output)
for ms, frame in observations.items():
    actual = output[(17 - frame) * size:(18 - frame) * size] if frame else output[17 * size:18 * size]
    expected = encode(images[ms])
    differences = sum(actual[y * 320 + x] != expected[y * 320 + x]
                      for y in range(159, 199) for x in range(92, 228))
    if differences:
        raise SystemExit(f"FAIL frame {frame} at {ms} ms: {differences} panel pixels differ")
print(f"PASS: {len(observations)} original floppy panel transition frames match pixel-for-pixel")

if len(sys.argv) == 3:
    replay = Path(sys.argv[2])
    log = (replay / "saves/dune-ios.log").read_text()
    expected_order = ("checkpoint c17-16", "button-down left 160 80", "Panel: floppy fold begins",
                      "button-up left 160 80", "Panel: floppy fold ends",
                      "Vision: floppy fine glance begins", "Vision: floppy glance ends",
                      "Panel: deferred mouse release delivered", "checkpoint c17-17")
    position = 0
    for item in expected_order:
        found = log.find(item, position)
        if found < 0:
            raise SystemExit(f"FAIL integrated replay: missing or out-of-order {item}")
        position = found + len(item)

    # The original host expands six-bit DAC values differently from SDL.
    # Compare in the original six-bit color space. Bounded step ranges allow
    # for host scheduling differences while requiring visible progression.
    color6 = {tuple(channel >> 2 for channel in rgb): value for rgb, value in palette.items()}
    if len(color6) != len(palette):
        raise SystemExit("The capture palette cannot be uniquely compared at six bits")
    # Frame numbers decrease as the fold proceeds. A still frame must not
    # satisfy every checkpoint, even if it matches one valid original step.
    possible_previous = {18}
    # Compare the opening half, whose source is the reconstructed room menu.
    # The outgoing dialogue menu still has independently known differences.
    for ms, allowed in ((420, range(5, 10)), (500, range(2, 7)),
                        (580, range(1, 4)), (660, range(0, 2))):
        image = Image.open(replay / "frames" / f"fold-{ms:04d}.png").convert("RGB")
        pixels = [color6.get(tuple(channel >> 2 for channel in image.getpixel((x, y))), -1)
                  for y in range(159, 199) for x in range(92, 228)]
        best = size
        matches = set()
        for frame in allowed:
            offset = 17 - frame if frame else 17
            candidate = output[offset * size:(offset + 1) * size]
            difference = sum(value != candidate[y * 320 + x]
                             for value, (y, x) in zip(pixels, ((y, x) for y in range(159, 199)
                                                               for x in range(92, 228))))
            best = min(best, difference)
            if not difference and any(frame < previous for previous in possible_previous):
                matches.add(frame)
        if not matches:
            raise SystemExit(f"FAIL integrated frame at {ms} ms: no progressing original step matches "
                             f"(closest allowed step differs by {best} pixels)")
        possible_previous = matches
    print("PASS: integrated replay displays original panel steps and holds the release through the glance")
