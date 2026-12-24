#!/usr/bin/env python3
"""Check the book of the DOS CD release against the original CD program.

The engine plays the original CD data headless. A picture is compared as the
SHA-256 of a rectangle in VGA 6-bit colours; the hashes below are those of the
pictures the original CD program drew (the explore tour: the book's cover and
first page), so no game picture is kept here.

- rows: the command box reads ALL TOPICS, TOPIC: PAUL ON DUNE, TOPIC: SPICE,
  TOPIC: THE FREMEN (both grey on day one) and Close book, which closes it
  (menu ds:2034, grey rows seg000:af00-af25).
- read: a journal word's entry is at dialogue base + 2 + 4 x index (b164): a
  new game's book reads the two lines the start-up recorded.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

# The original's pictures, as rectangles (x0, y0, x1, y1): explore-02-book.
COMMAND_BOX = (92, 159, 228, 199)
COVER_COMMANDS_SHA256 = '90886e81c783736fb0182cdf675dc79864f0aff4e9a59daa082fa0fd8293e035'

NEW_GAME = 'wait 500\n'
OPEN_BOOK = 'click left 48 166\nwait 200\n'
# The pointer is parked outside every compared rectangle before a picture.
PICTURE = 'move 319 199\nwait 20\ncheckpoint {}\n'


def click(x, y, wait=200):
    return 'click left %d %d\nwait %d\n' % (x, y, wait)


def six_bit_hash(path, box):
    """SHA-256 of a rectangle of a 320x200 picture in VGA 6-bit colours."""
    if not path.is_file():
        return 'no picture'
    with Image.open(path) as image:
        picture = image.convert('RGB')
    if picture.size != (320, 200):
        return 'not 320x200'
    return hashlib.sha256(bytes(value >> 2 for value in picture.crop(box).tobytes())).hexdigest()


class Run:
    """One engine run on the CD data with its own save folder."""

    def __init__(self, engine, data, out, script, saves=()):
        self.out = out
        (out / 'saves').mkdir(parents=True)
        (out / 'frames').mkdir()
        for name, content in saves:
            (out / 'saves' / name).write_bytes(content)
        (out / 'input.script').write_text(script + 'quit\n')
        config = out / 'game.ini'
        config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                          'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                          'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                          'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                          'dune_input=' + str(out / 'input.script') + '\n')
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
        log = out / 'saves' / 'dune-ios.log'
        for attempt in range(5):
            with (out / 'stdout.log').open('w') as stream:
                result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                         '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                        cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
            if result.returncode == 0 or log.is_file():
                break
        for audio in out.rglob('audio.raw'):
            audio.unlink()
        self.code = result.returncode
        self.log = log.read_text(errors='replace') if log.is_file() else ''

    def picture(self, name):
        return self.out / 'frames' / (name + '.png')


def in_order(log, parts, wrong):
    position = 0
    for part in parts:
        found = log.find(part, position)
        if found < 0:
            wrong.append('missing or out of order: ' + part)
            return
        position = found + len(part)


def same(run, name, box, expected, what, wrong):
    found = six_bit_hash(run.picture(name), box)
    if found != expected:
        wrong.append('%s differs from the original (%s)' % (what, found))


def check_rows(args, wrong):
    script = NEW_GAME + OPEN_BOOK + PICTURE.format('cover') + click(160, 171) + click(160, 195) + PICTURE.format('closed')
    run = Run(args.engine, args.cd_data, args.out / 'rows', script)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    same(run, 'cover', COMMAND_BOX, COVER_COMMANDS_SHA256, "the cover's command box", wrong)
    in_order(run.log, ('Book: opened', 'Book: topic 1,', 'Book: closed'), wrong)
    return "the CD's rows, and Close book closes it"


def check_read(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'read', NEW_GAME + OPEN_BOOK)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Book: journal 8456, entry 4442: "On Dune', 'Book: journal 8457, entry 4446: "Paul Atreides arrived'),
             wrong)
    return 'the journal words are read at base + 2 + 4 x index'


CASES = {'read': check_read, 'rows': check_rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('cases', nargs='*', choices=[[]] + sorted(CASES), help='default: all')
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    args.engine = args.engine.resolve(strict=True)
    args.cd_data = args.cd_data.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    failed = 0
    for name in args.cases or sorted(CASES):
        wrong = []
        summary = CASES[name](args, wrong)
        if wrong:
            failed += 1
            print('FAIL %s: %s; artifacts: %s' % (name, '; '.join(wrong), args.out / name))
        else:
            print('PASS %s: %s' % (name, summary))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
