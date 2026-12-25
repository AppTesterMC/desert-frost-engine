#!/usr/bin/env python3
"""Check the waves that run down a DOS dream's picture.

A frame task every 6 ticks runs video effect 0x0a over (8,0)-(312,148) (CD
2cc7, floppy 2f8e): 116 rows of one wave, shifted by the driver's table
(DNVGA 3487, DUNEVGA 32dd), starting one row lower at each step, period 148.
The engine shows a harvester-loss dream
(tests/regression/dos-dream-wave.script) and takes two pictures. Expected:
the speaker differs between them as captured, and is the same picture once
each one's wave is taken out.

--data takes the CD folder or a floppy folder.
"""
import argparse
from pathlib import Path
import sys

from PIL import Image

from check_dos_desert_harvesters import run

RUNS = ((1, 9), (2, 7), (3, 6), (4, 6), (5, 9), (4, 7), (3, 6), (2, 5), (1, 4), (0, 3),
        (-1, 3), (-2, 4), (-3, 5), (-4, 6), (-5, 9), (-4, 6), (-3, 6), (-2, 7), (-1, 8))
TABLE = [shift for shift, rows in RUNS for _ in range(rows)]
BOX = (90, 30, 140, 90)  # inside the speaker's face


def rows_of(picture, phase):
    """The box's rows with the wave of this phase taken out."""
    pixels = picture.load()
    rows = []
    for y in range(BOX[1], BOX[3]):
        k = (y - phase) % 148
        shift = TABLE[k] if k < len(TABLE) else 0
        rows.append(tuple(pixels[x + shift, y] for x in range(BOX[0], BOX[2])))
    return rows


def differing(a, b):
    return sum(p != q for left, right in zip(a, b) for p, q in zip(left, right)) / (len(a) * len(a[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    script = Path(__file__).resolve().parents[1] / 'tests/regression/dos-dream-wave.script'
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    ride = out / 'dream.script'
    ride.write_text(script.read_text())
    code = run(engine, data, ride, out, 'dream', True, 'dune_story_setup=harvester-vision-desert\n')
    wrong = [f'engine exit {code}'] if code else []
    paths = [out / 'frames' / f'{name}.png' for name in ('wave-a', 'wave-b')]
    if not all(p.is_file() for p in paths):
        wrong.append('no pictures of the dream')
    else:
        first, second = (Image.open(p).convert('RGB') for p in paths)
        as_taken = differing([[first.getpixel((x, y)) for x in range(BOX[0], BOX[2])] for y in range(BOX[1], BOX[3])],
                             [[second.getpixel((x, y)) for x in range(BOX[0], BOX[2])] for y in range(BOX[1], BOX[3])])
        if as_taken < 0.2:
            wrong.append(f'the picture does not move ({as_taken:.0%} of the face differs)')
        else:
            a = [rows_of(first, p) for p in range(148)]
            b = [rows_of(second, p) for p in range(148)]
            left = min(differing(i, j) for i in a for j in b)
            if left > 0.02:
                wrong.append(f'the difference is not the wave ({left:.0%} left)')
    if wrong:
        print('FAIL dream wave: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS dream wave: the picture waves as the drivers\' table says; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
