#!/usr/bin/env python3
"""Check who stands in the DOS mirror, and where.

The original draws MIRROR.HSQ's room, then the portrait or portraits, then the
gilt frame (floppy 129d-12dc and 12df-131c, CD 0edb-0f08). Alone, Paul stands
where his sheet puts him. When Chani travels with him (ds:10 bit 7) she is
drawn first, 15 rows lower, and he 45 columns to the right.

The script composes both pictures itself from the game files and compares the
engine's mirror with them, on a new game and on the same game with Chani
travelling: that second state is constructed, by patching a save the engine
wrote, and no original picture of it was captured (explore-21-mirror is the
original's picture of Paul alone). A last real-time run opens the mirror with
Chani and looks for her opening words in the log.

The game files are the user's own; the save and pictures stay in the output
folder.
"""
import argparse
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

from PIL import Image

import dune_dat
import dune_save_patch
import dune_sprite_sheet

SEGMENT = {'floppy': 4718, 'cd': 4705}
SAVE_NAME = {'floppy': 'DUNE21S%d.SAV', 'cd': 'DUNE37S%d.SAV'}


def word(data, offset):
    return struct.unpack_from('<H', data, offset)[0]


def animation(sheet, number, frame):
    """The images, (sprite, x, y), of one frame of one animation set, at the sheet's own place."""
    table = word(sheet, 0)
    block = next(table + word(sheet, table + 2 * i) for i in range(word(sheet, table) // 2)
                 if word(sheet, table + word(sheet, table + 2 * i)) == 0)
    left, top = struct.unpack_from('<hh', sheet, block + 4)
    groups = block + 14
    toc = block + 14 + word(sheet, block + 12) - 2
    cursor = toc + word(sheet, toc + 2 * number)
    refs, passed = [], 0
    while sheet[cursor] != 0xff:
        if sheet[cursor] == 0:
            if passed == frame:
                break
            passed += 1
            refs = []
        else:
            refs.append(sheet[cursor] - 2)
        cursor += 1
    images = []
    for ref in refs:
        cursor = groups + word(sheet, groups + 2 * ref)
        while sheet[cursor]:
            images.append((sheet[cursor] - 1, left + sheet[cursor + 1], top + sheet[cursor + 2]))
            cursor += 3
    return images


def compose(load, expression, chani):
    """The 320 x 152 mirror as RGB bytes, from the game files."""
    mirror, paul = load('MIRROR.HSQ'), load('PAUL.HSQ')
    colours = {}
    indices = bytearray(320 * 152)

    def draw(sheet_sprites, number, x, y):
        width, height, pixels = sheet_sprites[number]
        for row in range(height):
            for column in range(width):
                if pixels[row][column] and 0 <= x + column < 320 and 0 <= y + row < 152:
                    indices[(y + row) * 320 + x + column] = pixels[row][column]

    mirror_colours, room = dune_sprite_sheet.sprites(mirror)
    colours.update(mirror_colours)
    draw(room, 0, 0, 0)
    draw(room, 1, 0, 0)
    faces = [(load('CHAN.HSQ'), 4, 0, 15)] if chani else []
    faces.append((paul, expression, 45 if chani else 0, 0))
    for sheet, number, dx, dy in faces:
        face_colours, sprites = dune_sprite_sheet.sprites(sheet)
        colours.update(face_colours)
        for sprite, x, y in animation(sheet, number, 0):
            draw(sprites, sprite, x + dx, y + dy)
    colours.update(mirror_colours)
    draw(room, 2, 0, 0)
    return bytes(c for i in indices for c in (colours.get(i, (0, 0, 0)) if i else (0, 0, 0)))


def run(engine, data, out, script, seconds, checkpoints=True):
    """One engine run over out/saves; returns the log."""
    (out / 'saves').mkdir(parents=True, exist_ok=True)
    (out / 'frames').mkdir(exist_ok=True)
    (out / 'input.script').write_text(script)
    (out / 'engine.ini').write_text('[scummvm]\nsavepath=%s\ndune_input=%s\n%sdune_rng_seed=1\n' % (
        out / 'saves', out / 'input.script',
        'dune_checkpoint_dir=%s\n' % (out / 'frames') if checkpoints else ''))
    log = out / 'saves' / 'dune-ios.log'
    if log.exists():
        log.unlink()
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with open(out / 'stdout.log', 'w') as stream:
        try:
            subprocess.run([str(engine), '-c', str(out / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=%s' % data, 'dune'], cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                           timeout=seconds)
        except subprocess.TimeoutExpired:
            pass
    return log.read_text(errors='replace') if log.exists() else ''


def differing(picture, path):
    """Share of the view's pixels that are not the composed picture's, the folded head's rows left out."""
    if not path.exists():
        return 1.0
    got = Image.open(path).convert('RGB').crop((0, 0, 320, 152)).tobytes()
    wrong = sum(1 for i in range(0, len(got), 3)
                if not (i // 3 // 320 >= 144 and 126 <= i // 3 % 320 < 194) and
                sum(abs(got[i + k] - picture[i + k]) for k in range(3)) > 24)
    return wrong / (320 * 152)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine', help='the engine binary')
    parser.add_argument('output', help='new folder for the runs and their pictures; must not exist')
    parser.add_argument('--data', required=True, help='the floppy folder, or the folder with the CD files')
    args = parser.parse_args()
    engine = Path(args.engine).resolve()
    out = Path(args.output).resolve()
    data = Path(args.data).resolve()
    release = 'cd' if (data / 'DUNE.DAT').exists() else 'floppy'
    if release == 'cd':
        archive = dune_dat.Dat(data / 'DUNE.DAT')
        load = archive.load
    else:
        def load(name):
            return dune_dat.load_file(data / name)
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error('output already exists: %s' % out)

    # The new game's throne room, up to Paul's room and the mirror.
    start = 'wait 15000\nclick left 275 164\nwait 2500\n'
    mirror = 'click left 160 171\nwait 3000\ncheckpoint %s\n'
    failures = []
    run(engine, data, out / 'alone', start + mirror % 'alone' +
        'click left 160 179\nwait 2500\nclick left 160 163\nwait 3000\nquit\n', 200)
    saves = sorted((out / 'alone' / 'saves').glob(SAVE_NAME[release].replace('%d', '*')))
    if not saves:
        print('FAIL the mirror wrote no save')
        return 1
    wrong = differing(compose(load, 0, False), out / 'alone' / 'frames' / 'alone.png')
    print('%s alone: %.2f %% of the view differs' % (release, 100 * wrong))
    if wrong > 0.001:
        failures.append('Paul alone is not where his sheet puts him')

    packed = saves[0].read_bytes()
    body = bytearray(dune_save_patch.unpack(packed))
    base = len(body) - SEGMENT[release]
    body[base + 0x10] |= 0x80  # ds:10: Chani travels with Paul
    for name in ('chani', 'live'):
        (out / name / 'saves').mkdir(parents=True)
        (out / name / 'saves' / saves[0].name).write_bytes(dune_save_patch.pack(bytes(body), packed))
    load_it = mirror % 'before-load' + 'click left 160 171\nwait 2500\nclick left 160 163\nwait 4000\n'
    log = run(engine, data, out / 'chani', start + load_it + mirror % 'chani' + 'quit\n', 200)
    wrong = differing(compose(load, 0, True), out / 'chani' / 'frames' / 'chani.png')
    print('%s with Chani: %.2f %% of the view differs' % (release, 100 * wrong))
    if wrong > 0.001:
        failures.append('Paul and Chani are not composed as the original does it')

    # Real time: the intro is skipped, then the same clicks. Her opening words are logged.
    skip = ('wait 3000\nkey ESC\nwait 4000\nkey ESC\nwait 6000\n' if release == 'floppy' else
            'wait 8000\nkey ESC\nwait 6000\nkey ESC\nwait 6000\n')
    log = run(engine, data, out / 'live', skip + 'click left 275 164\nwait 3000\nclick left 160 171\nwait 3000\n'
              'click left 160 171\nwait 2500\nclick left 160 163\nwait 4000\nclick left 160 171\nwait 8000\n'
              'quit\n', 90, checkpoints=False)
    spoke = re.search(r'Mirror: Chani speaks set (\d) beside Paul', log)
    print('%s real time: %s' % (release, spoke.group(0) if spoke else 'no opening words'))
    if not spoke or int(spoke.group(1)) > 3:
        failures.append('Chani did not speak one of her sets 0-3 as the mirror opened')

    for failure in failures:
        print('FAIL', failure)
    print('FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
