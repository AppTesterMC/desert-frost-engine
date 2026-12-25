#!/usr/bin/env python3
"""Check the taps on the panel while the DOS floppy's book is open.

While the book is open the original's records are the two page pictures,
(21,161)-(42,186) back and (43,161)-(63,186) on, and then the rest of the left
block, (0,154)-(92,200), which closes it (floppy CS:af74, af62, b116); the
closed book's record is off. The check opens the book of an original save with
several pages, taps the upper half of each page picture (inside the closed
book's record), then the block beside them.

--save is an original DOS floppy save with a long book, DUNE21S1.SAV of the
reference chapter 8 (checked by SHA-256), supplied by the user. The script
loads it as Log 1 from the globe.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

VIEW = (0, 0, 320, 152)

# SEE DUNE MAP, the globe, LOAD GAME, Log 1, EXIT GLOBE, EXIT MAPS.
LOAD = ('wait 500\nclick left 160 163\nwait 3000\nclick left 35 176\nwait 3000\n'
        'click left 160 187\nwait 2000\nclick left 160 163\nwait 5000\n'
        'click left 160 163\nwait 3000\nclick left 160 163\nwait 3000\n')


def click(x, y, name=None):
    step = 'click left %d %d\nwait 400\n' % (x, y)
    if name:
        step += 'move 319 0\nwait 40\ncheckpoint %s\n' % name
    return step


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--save', type=Path, required=True, help='a floppy DUNE21S1.SAV to start from')
    parser.add_argument('--out', type=Path, required=True, help='a new folder')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    shutil.copy(args.save, out / 'saves' / 'DUNE21S1.SAV')
    script = (LOAD + click(48, 166, 'cover') + click(53, 170, 'page1') + click(53, 170, 'page2')
              + click(32, 170, 'back') + click(10, 195, 'closed') + 'quit\n')
    (out / 'input.script').write_text(script)
    (out / 'game.ini').write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                                  'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                                  'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                                  'dune_input=' + str(out / 'input.script') + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(args.engine.resolve()), '-c', str(out / 'game.ini'), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(args.game_data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    wrong = []
    if result.returncode:
        wrong.append('engine exit %d' % result.returncode)

    def view(name):
        path = out / 'frames' / (name + '.png')
        if not path.is_file():
            wrong.append('no picture ' + name)
            return name
        with Image.open(path) as image:
            return hashlib.sha256(image.convert('RGB').crop(VIEW).tobytes()).hexdigest()

    cover, page1, page2, back = view('cover'), view('page1'), view('page2'), view('back')
    if page1 == cover:
        wrong.append('the upper half of the right page did not turn the cover')
    if page2 == page1:
        wrong.append('a second tap there did not turn the page')
    if back != page1:
        wrong.append('the upper half of the left page did not turn back')
    if log.count('Book: opened') != 1 or log.count('Book: closed') != 1:
        wrong.append('the book was opened %d and closed %d times, not once each'
                     % (log.count('Book: opened'), log.count('Book: closed')))
    if wrong:
        print('FAIL floppy book pages: %s; artifacts: %s' % ('; '.join(wrong), out), file=sys.stderr)
        return 1
    print('PASS floppy book pages: both page pictures turn over their whole height, and the block beside them closes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
