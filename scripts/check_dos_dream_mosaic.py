#!/usr/bin/env python3
"""Check the mosaic at a DOS dream's two ends, on either release.

The original brings the dream up (CD seg000:2c92, floppy CS:2f4c) and takes
it away (CD 2c8a, floppy 2f44) with driver effect 6 (CD DNVGA 2d53, floppy
DUNEVGA 2bf3): the 152-row view in blocks of 2x2, 4x4 and 8x8 pixels of the
old picture, the new palette, then 8x8, 4x4 and 2x2 blocks of the new one.
Each pass stamps whole screens of blocks, each block taking the colour of one
of its pixels, the next one a stamp later (the driver's three tables), until
0x24 ticks have gone.

The engine shows a harvester-loss dream in the desert
(dune_story_setup=harvester-vision-desert) in a real-time run with its movie
recording on; a tap then ends the dream. A one-millisecond picture marks where
each effect starts and ends. Every picture between two marks must be what the
loop written out here from the driver's code can show: the blocks of one stamp
up to some place in raster order, the stamp before it from there on; the six
passes in order, the old picture's before the new one's.

--data takes the CD folder or a floppy folder.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

SIZES = (2, 4, 8, 8, 4, 2)
# The driver's tables as (x, y) inside a block: words y * 320 + x.
TABLES = {
    2: (0x000, 0x141, 0x001, 0x140),
    4: (0x141, 0x3c0, 0x283, 0x002, 0x140, 0x3c2, 0x000, 0x281,
        0x003, 0x3c1, 0x142, 0x3c3, 0x282, 0x001, 0x143, 0x280),
    8: (0x3c3, 0x640, 0x505, 0x284, 0x3c0, 0x644, 0x280, 0x503,
        0x285, 0x643, 0x3c4, 0x645, 0x504, 0x283, 0x3c5, 0x502),
}


def stamp(source, size, word):
    """One whole screen of blocks (CD DNVGA 2ec1, 2ef9, 2f31)."""
    y, x = divmod(word, 320)
    return np.repeat(np.repeat(source[y::size, x::size], size, axis=0), size, axis=1)


def codes(a):
    return (a[..., 0].astype(np.int64) << 16) | (a[..., 1].astype(np.int64) << 8) | a[..., 2]


def shows(frame, now, before, size, recoloured=False):
    """Whether frame is `now` up to a place in raster order and `before` after
    it. recoloured: `before` is on screen under another palette, so each of its
    colours may show as any one other colour."""
    rows, columns = 152 // size, 320 // size

    def blocks(a):
        return a.reshape(rows, size, columns, size).swapaxes(1, 2).reshape(rows * columns * size * size)

    f, n, b = blocks(codes(frame)), blocks(codes(now)), blocks(codes(before))
    new = f == n
    # The block being written is new in its first pixels only: the boundary is
    # the first pixel that is not the new stamp's.
    boundary = len(new) if new.all() else int(np.argmin(new))
    if not recoloured:
        return bool((f[boundary:] == b[boundary:]).all())
    pairs = np.unique((b[boundary:] << 24) | f[boundary:])
    return len(np.unique(pairs >> 24)) == len(pairs)


def place(frame, old, new, first_pass, sizes=SIZES, switch=3):
    """The first pass from first_pass on that can show this view: the passes
    before `switch` stamp the old picture, the others the new one."""
    for number in range(first_pass, len(sizes)):
        size = sizes[number]
        source = old if number < switch else new
        table = TABLES[size]
        for k, word in enumerate(table):
            now = stamp(source, size, word)
            # The stamp before: the one the table gave last (its end, when
            # the table starts over), or what the pass before left.
            tries = [(stamp(source, size, table[k - 1]), False)]
            if number == 0 and k == 0:
                tries.append((old, False))
            elif number == switch and k == 0:
                # What the pass before left, now under the new palette.
                tries += [(stamp(old, sizes[number - 1], w), True) for w in TABLES[sizes[number - 1]]]
            elif number and k == 0:
                last = sizes[number - 1]
                previous = old if number - 1 < switch else new
                tries += [(stamp(previous, last, w), False) for w in TABLES[last]]
            if any(shows(frame, now, before, size, recoloured) for before, recoloured in tries):
                return number
    return None


def rgb(path):
    with Image.open(path) as picture:
        return np.asarray(picture.convert('RGB')).copy()


def check_effect(frames):
    old, new = rgb(frames[0]), rgb(frames[-1])
    if (old[:152] != new[:152]).any(axis=2).mean() < 0.3:
        return 'the two pictures are alike'
    number, seen = 0, set()
    for index, path in enumerate(frames[1:-1], 1):
        frame = rgb(path)
        found = place(frame[:152], old[:152], new[:152], number)
        if found is None:
            return f'picture {index} of {len(frames) - 2} ({path.name}) is no state of the driver\'s loop after pass {number + 1}'
        number = found
        seen.add(found)
        if found < 3 and (frame[152:] != old[152:]).any():
            return f'picture {index}: the panel changed before the palette did'
    if len(seen) < 6:
        return f'only passes {sorted(n + 1 for n in seen)} of 6 were seen'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    release = 'CD' if (data / 'DNCDPRG.EXE').is_file() else 'floppy'
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for folder in ('saves', 'frames', 'movie'):
        (out / folder).mkdir()
    (out / 'input.script').write_text('wait 4000\ncheckpoint dream\nclick left 160 80\nwait 3000\n'
                                      'checkpoint after\nquit\n')
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\n'
                      'dune_real_time=true\ndune_story_setup=harvester-vision-desert\n'
                      f'savepath={out}/saves\ndune_checkpoint_dir={out}/frames\n'
                      f'dune_record={out}/movie\ndune_input={out}/input.script\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves/dune-ios.log'
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', f'--path={data}', 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    wrong = [f'engine exit {result.returncode}'] if result.returncode else []
    for end in ('entry', 'exit'):
        for edge in ('begins', 'ends'):
            if f'Vision: {release} dream {end} {edge}' not in log:
                wrong.append(f'no "dream {end} {edge}" in the log')
    movie = sorted((out / 'movie').glob('*.bmp'))
    marks = [i for i, path in enumerate(movie) if path.name.endswith('-d00001.bmp')]
    counts = []
    if len(marks) != 4:
        wrong.append(f'{len(marks)} marks in the movie, 4 expected')
    else:
        for end, first, last in (('entry', marks[0], marks[1]), ('exit', marks[2], marks[3])):
            problem = check_effect(movie[first:last + 1])
            counts.append(last - first - 1)
            if problem:
                wrong.append(f'{end}: {problem}')
        if (out / 'frames/after.png').is_file():
            share = (rgb(out / 'frames/after.png')[:152] == rgb(movie[marks[3]])[:152]).all(axis=2).mean()
            if share < 0.95:
                wrong.append(f'the exit does not end on the view that follows ({share:.0%} alike)')
        else:
            wrong.append('no picture after the dream')
    if wrong:
        print(f'FAIL dream mosaic ({release}): ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS dream mosaic ({release}): {counts[0]} pictures of the entry and {counts[1]} of the exit, each a '
          f'state of the driver\'s six passes; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
