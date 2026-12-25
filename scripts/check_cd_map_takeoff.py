#!/usr/bin/env python3
"""Check that the DOS CD greys TAKE AN ORNITHOPTER in the throne room's map.

The CD's rule (seg000:8795-87c3, floppy 948f-94bd): the row is greyed when
ds:08 is 0xff, or when ds:08 (the place's type) is 0x20 or more and ds:0b (the
room) is 3 or more. The throne room is room 10 of the palace. The original
program's picture of the same map (cd-after-touch.png, a capture passed in by
path, not in the repository) shows the row grey. The case loads the CD's own
new-game save and opens the map from the throne room; the row's pixels (text
and background) must equal the original's, which is compared only on the row
(96-224 x 183-191), the one thing the rule decides, at VGA's 6-bit colours (the
engine's palette differs from the original's by one unit in 8 bits).
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

import dune_save_patch

SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
ROW = (96, 183, 224, 191)  # TAKE AN ORNITHOPTER, row 4 of the flat map's panel: (x0, y0, x1, y1)
BODY_BYTES = 22138


def row_pixels(path):
    """The row in VGA 6-bit colours: the engine's palette differs by one unit in 8 bits."""
    with Image.open(path) as image:
        return bytes(value >> 2 for value in image.convert('RGB').crop(ROW).tobytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--original-save', type=Path, required=True, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--original-picture', type=Path, required=True,
                        help='the original CD picture of the map from the throne room (cd-after-touch.png)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    packed = args.original_save.read_bytes()
    if hashlib.sha256(packed).hexdigest() != SAVE_SHA256:
        parser.error('unexpected original save')
    if len(dune_save_patch.unpack(packed)) != BODY_BYTES:
        parser.error('unexpected save layout')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    (out / 'saves' / 'DUNE37S1.SAV').write_bytes(packed)
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_real_time=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(root / 'tests/regression/cd-map-takeoff.script') + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (out / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                 '--path=' + str(data), 'dune:dune'],
                                cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    wrong = []
    if result.returncode:
        wrong.append(f'engine exit {result.returncode}')
    picture = out / 'frames' / 'map-throne.png'
    if not picture.is_file():
        wrong.append('no map picture')
    elif row_pixels(picture) != row_pixels(args.original_picture):
        wrong.append('the TAKE AN ORNITHOPTER row differs from the original (greyed or not)')
    if wrong:
        print('FAIL cd map takeoff: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd map takeoff: TAKE AN ORNITHOPTER is greyed in the throne room, as in the original; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
