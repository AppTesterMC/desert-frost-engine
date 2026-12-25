#!/usr/bin/env python3
"""Check the steering bands beside the cockpit window on the DOS CD.

The floppy's cockpit (CD seg000:dc74-dcdc, floppy d631-d69c) shows a
directional pointer in a 50-px band left or right of the window, or a 25-px
band above or below it, and its click dispatches to the nav arrow of that
direction (CD d694, floppy d093). The engine had the bands on the floppy and
the Amiga only, so a click there did nothing on the DOS CD.

The case opens the orni cockpit with the developer key dune_test_cockpit=1 on
the CD data; it clicks 30 px left of the window and then 10 px above it. The
map window (81, 45)-(241, 134) must change after each band click. The rule
comes from the CD code, which was read; the original program was not run.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

WINDOW = (81, 45, 241, 134)


def window_pixels(frames, name):
    with Image.open(frames / (name + '.png')) as image:
        return image.convert('RGB').crop(WINDOW).tobytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    frames = out / 'frames'
    frames.mkdir()
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_test_cockpit=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(frames) + '\n'
                      'dune_input=' + str(root / 'tests/regression/cd-cockpit-bands.script') + '\n')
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
    names = ('cockpit-open', 'cockpit-left', 'cockpit-up')
    if all((frames / (name + '.png')).is_file() for name in names):
        opened = window_pixels(frames, names[0])
        if window_pixels(frames, names[1]) == opened:
            wrong.append('the left band (30 px left of the window) did not steer the map')
        if window_pixels(frames, names[2]) == window_pixels(frames, names[1]):
            wrong.append('the top band (10 px above the window) did not steer the map')
    else:
        wrong.append('no cockpit pictures')
    if wrong:
        print('FAIL cd cockpit bands: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd cockpit bands: the left and the top band steer the map; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
