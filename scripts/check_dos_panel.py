#!/usr/bin/env python3
"""Check the control panel of a room on the DOS releases (floppy and CD).

The day window (floppy CS:1d7c-1de2, CD 1a34-1a9a): the sun is clipped to
x 6-29, y 181-189, and the day number stands at y 190, three figures with
blanks for the leading zeros, from x 11, 9 or 7 as it has three, two or one.
The compass box (floppy CS:d135-d14d, ds:2974) is filled up to but without
column 296 and row 193, where the frame's round corners show, in the room and
on the globe.

The engine writes a new game's log, copies of it with other game times
(ds:2) are loaded, and the throne room is looked at. No game data is kept.
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

from PIL import Image

import dune_save_patch
import dune_sprite_sheet

# Save prefix, data segment length, the globe's SAVE GAME and LOAD GAME rows.
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 187), 'cd': ('DUNE37S', 4705, 187, 179)}
# Game time and the day it shows, ((time + 3) >> 4) + 1: periods 0, when the
# sun is rising behind the window's rim, and 7, when it is high.
TIMES = {'low': (80, 6), 'high': (87, 6), 'two': (896, 57), 'three': (1952, 123)}


def click(x, y):
    return 'click left %d %d\nwait 1000\n' % (x, y)


def run(engine, data, out, script, seeds, release):
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    for name, packed in seeds.items():
        (out / 'saves' / name).write_bytes(packed)
    (out / 'input.script').write_text('wait 1000\n' + script + 'quit\n')
    config = ('[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\n'
              'dune_no_music=1\ndune_language=1\ndune_rng_seed=1\n') % (
                  out / 'saves', out / 'input.script', out / 'frames')
    config += 'dune_skip_cd_story=1\n' if release == 'cd' else 'dune_floppy_start=99\ndune_intro_start=99\n'
    (out / 'game.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with (out / 'stdout.log').open('w') as stream:
        subprocess.run([str(engine), '-c', str(out / 'game.ini'), '--gfx-mode=surface', '--no-fullscreen',
                        '--path=' + str(data), 'dune'], cwd=out, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, timeout=180)
    for audio in out.rglob('audio.raw'):
        audio.unlink()


def day_pixels(font, day):
    """The small font's pixels of the day number, where the DOS programs put it."""
    x, pixels = 11 if day >= 100 else 9 if day >= 10 else 7, set()
    for character in ('%3u' % day).encode():
        for row in range(7):
            bits = font[1408 + character * 7 + row]
            pixels |= {(x + column, 190 + row) for column in range(8) if bits & (0x80 >> column)}
        x += font[128 + character]
    return pixels


def day_failure(image, font, day):
    wanted = day_pixels(font, day)
    ink = image.getpixel(min(wanted))
    seen = {(x, y) for x in range(6, 30) for y in range(190, 198) if image.getpixel((x, y)) == ink}
    return None if seen == wanted else 'day %d is not written at its place' % day


def corner_failure(image, frame):
    """ICONES frame 3 at (228,152), the panel's right end: its pixels in column
    296 and row 193 must show the colour their palette index has elsewhere."""
    width, height, pixels = frame
    colours, corners = {}, []
    for j in range(height):
        for i in range(width):
            index, x, y = pixels[j][i], 228 + i, 152 + j
            if not index or x >= 320 or y >= 200:
                continue
            if 254 <= x <= 296 and 162 <= y <= 193:
                if x == 296 or y == 193:
                    corners.append((x, y, index))
            else:
                colours.setdefault(index, image.getpixel((x, y)))
    painted = [(x, y) for x, y, index in corners if index in colours and image.getpixel((x, y)) != colours[index]]
    return 'the compass box is filled over the corners at %s' % painted if painted or not corners else None


def check_release(engine, data, out, release, floppy):
    prefix, size, save_row, load_row = RELEASES[release]
    to_globe = click(160, 163) + click(35, 176)
    run(engine, data, out / 'new', to_globe + click(160, save_row) + click(160, 163), {}, release)
    start = out / 'new' / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed = start.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - size
    font = dune_sprite_sheet.unhsq((floppy / 'DUNECHAR.HSQ').read_bytes())
    frame = dune_sprite_sheet.sprites(dune_sprite_sheet.unhsq((floppy / 'ICONES.HSQ').read_bytes()))[1][3]

    failures, frames = [], {}
    for name, (time, day) in TIMES.items():
        copy = bytearray(body)
        struct.pack_into('<H', copy, base + 2, time)
        away = out / name
        # LOAD GAME, the log, EXIT GLOBE, EXIT MAPS: the throne room.
        run(engine, data, away, to_globe + click(160, load_row) + click(160, 163) + click(160, 163)
            + click(160, 163) + 'checkpoint room\n', {prefix + '1.SAV': bytes(dune_save_patch.pack(copy, packed))},
            release)
        path = away / 'frames' / 'room.png'
        if not path.is_file():
            return ['the log did not load into the room (see %s)' % away]
        frames[name] = Image.open(path).convert('RGB')
        for failure in (day_failure(frames[name], font, day), corner_failure(frames[name], frame)):
            if failure:
                failures.append('%s (see %s)' % (failure, away))

    # The globe's panel, from the room.
    away = out / 'globe'
    run(engine, data, away, to_globe + 'checkpoint globe\n', {}, release)
    path = away / 'frames' / 'globe.png'
    failure = corner_failure(Image.open(path).convert('RGB'), frame) if path.is_file() else 'the globe did not open'
    if failure:
        failures.append('%s (see %s)' % (failure, away))

    # The same day with the sun low and high: below the window nothing differs.
    if frames['low'].crop((6, 181, 30, 190)).tobytes() == frames['high'].crop((6, 181, 30, 190)).tobytes():
        failures.append('the sun does not move in its window (see %s)' % out)
    if frames['low'].crop((6, 190, 30, 199)).tobytes() != frames['high'].crop((6, 190, 30, 199)).tobytes():
        failures.append('the low sun hangs over the rim of its window (see %s)' % (out / 'low'))
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    floppy = args.game_data.resolve(strict=True)
    releases = [('floppy', floppy)] + ([('cd', args.cd_data.resolve(strict=True))] if args.cd_data else [])
    failures = []
    for release, data in releases:
        failures += ['%s: %s' % (release, f) for f in check_release(engine, data, out / release, release, floppy)]
    for failure in failures:
        print('FAIL panel:', failure)
    if failures:
        return 1
    print('PASS panel: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
