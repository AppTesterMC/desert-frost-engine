#!/usr/bin/env python3
"""Compare the timed floppy-evening.script captures with the original DOS captures.

The original directory must contain desert.png and e00.png through e39.png.
The engine directory must contain e00.png through e39.png, taken at the same
500 ms intervals using dune_real_time=true and dune_rng_seed=1.
"""
import argparse
from pathlib import Path

from PIL import Image, ImageChops


VGA = bytes(value >> 2 for value in range(256))


def view(directory, name):
    with Image.open(directory / (name + ".png")) as image:
        if image.size != (320, 200):
            raise ValueError(f"{name} must be a native 320x200 screenshot")
        viewport = image.convert("RGB").crop((0, 0, 320, 152))
    return Image.frombytes("RGB", viewport.size, viewport.tobytes().translate(VGA))


def differing_pixels(left, right):
    red, green, blue = ImageChops.difference(left, right).split()
    delta = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return delta.width * delta.height - delta.histogram()[0]


def adjacent_presentations(sample, before, after, offset):
    # Each trip through the original 2D97/2DC2 copy loop touches 40 x 19
    # pixels on an 8-pixel grid. Only that grid can differ between these
    # two neighboring completed presentations and the sample inside it.
    earlier = sample.copy()
    later = sample.copy()
    for y in range(offset[1], sample.height, 8):
        for x in range(offset[0], sample.width, 8):
            earlier.putpixel((x, y), before.getpixel((x, y)))
            later.putpixel((x, y), after.getpixel((x, y)))
    return earlier, later


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("engine", type=Path)
    args = parser.parse_args()
    black = Image.new("RGB", (320, 152))
    # Native e00 stopped at 2020:2D97, grid 60, offset 08C5, after 759
    # stores. e01 stopped at 2020:2DC2, grid 98, offset 0784, after 614.
    spiral = {
        0: (view(args.original, "desert"), black, (5, 7)),
        1: (black, view(args.original, "e03"), (4, 6)),
    }
    failures = 0
    exact = 0
    for i in range(40):
        name = f"e{i:02d}"
        original = view(args.original, name)
        frame = view(args.engine, name)
        changed = differing_pixels(original, frame)
        if changed == 0:
            exact += 1
            continue
        if i in spiral:
            earlier, later = adjacent_presentations(original, *spiral[i])
            if frame.tobytes() in (earlier.tobytes(), later.tobytes()):
                print(f"{name}: {changed} differing pixels, exactly one adjacent complete VGA grid")
                continue
        failures += 1
        print(f"{name}: FAIL, {changed} differing pixels")
    print(f"{exact}/40 exact VGA viewports, {failures} unexplained differences")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
