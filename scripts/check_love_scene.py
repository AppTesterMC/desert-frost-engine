#!/usr/bin/env python3
"""Check that the love scene's two kiss pictures lie over the open desert.

The scene's actions 05 and 06 draw CHANKISS.HSQ's two silhouettes over the
view (sprite 0 at 78,33 and sprite 1 at 26,4). The original has them over the
night desert too (captures chapters/ch11, c11-40-c5, c6, c8 and c9); the
engine drew them over rooms only.

The engine stages the scene in the desert with the developer setup
love-desert (a constructed state), and the script looks for each sprite, in
its own colours, in the pictures taken at the scene's " Continue..." steps.
The pictures of the lines between the shots must show no kiss behind the
speaker (the original's c11-40-c7 has the plain night desert there).

The compass stays lit under the first line and both kisses (c11-40-c4 to c6)
and is dark from the next line on (c7), after the scene's action 02 draws the
room with its panel.
The game files are the user's own; the pictures stay in the output folder.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageChops

from check_floppy_battle_compass import box_state
import dune_dat
import dune_sprite_sheet

KISSES = ((0, 78, 33), (1, 26, 4))


def shown(picture, sheet, number, left, top):
    """Share of the sprite's opaque pixels that the picture shows in the sprite's colours."""
    colours, sprites = dune_sprite_sheet.sprites(sheet)
    width, height, pixels = sprites[number]
    total = same = 0
    for row in range(height):
        for column in range(width):
            index = pixels[row][column]
            if not index or not (0 <= left + column < 320 and 0 <= top + row < 152) or index not in colours:
                continue
            total += 1
            got = picture.getpixel((left + column, top + row))
            same += sum(abs(got[k] - colours[index][k]) for k in range(3)) <= 24
    return same / total if total else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', required=True, help='the floppy folder, or the folder with the CD files')
    args = parser.parse_args()
    engine = Path(args.engine).resolve()
    out = Path(args.output).resolve()
    data = Path(args.data).resolve()
    if (data / 'DUNE.DAT').exists():
        sheet = dune_dat.Dat(data / 'DUNE.DAT').load('CHANKISS.HSQ')
    else:
        sheet = dune_dat.load_file(data / 'CHANKISS.HSQ')
    shutil.rmtree(out, ignore_errors=True)
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    steps = 8
    (out / 'input.script').write_text('wait 3000\n' + ''.join(
        'checkpoint s%d\nclick left 160 163\nwait 2000\n' % i for i in range(steps)) + 'quit\n')
    (out / 'engine.ini').write_text(
        '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_rng_seed=1\ndune_story_setup=love-desert\n'
        'dune_scene_scripts=1\n' % (out / 'saves', out / 'input.script', out / 'frames'))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with open(out / 'stdout.log', 'w') as stream:
        try:
            subprocess.run([str(engine), '-c', str(out / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=%s' % data, 'dune'], cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                           timeout=120)
        except subprocess.TimeoutExpired:
            pass
    log = out / 'saves' / 'dune-ios.log'
    failures = []
    if not log.exists() or 'Scene: script 0x1313 starts' not in log.read_text(errors='replace'):
        failures.append('the love scene did not start')
    best = [0.0, 0.0]
    for i in range(steps):
        path = out / 'frames' / ('s%d.png' % i)
        if path.exists():
            picture = Image.open(path).convert('RGB')
            for n, (number, left, top) in enumerate(KISSES):
                best[n] = max(best[n], shown(picture, sheet, number, left, top))
    for n, share in enumerate(best):
        print('kiss sprite %d: %.2f %% of its pixels shown in the best picture' % (n, 100 * share))
        if share < 0.99:
            failures.append('kiss sprite %d is not drawn over the desert' % n)
    # The lines after the second and after the first sprite (steps 3 and 7)
    # have the same plain desert behind the speaker: no kiss stays under her.
    # On the floppy their balloons, which differ in height, start at the
    # speaker's x (Chani: 104, ds:28fe), so the comparison ends there.
    lines = [out / 'frames' / ('s%d.png' % i) for i in (3, 7)]
    if all(path.exists() for path in lines):
        behind = [Image.open(path).convert('RGB').crop((0, 0, 104, 120)) for path in lines]  # above the CD's subtitles
        box = ImageChops.difference(behind[0], behind[1]).getbbox()
        print('behind the speaker after either sprite: %s' % ('the same' if box is None else 'differs in %s' % (box,)))
        if box is not None:
            failures.append('a kiss stays drawn behind the speaker')
    boxes = [box_state(out / 'frames' / ('s%d.png' % i)) if (out / 'frames' / ('s%d.png' % i)).exists() else 'none'
             for i in range(steps)]
    print('compass at the steps: %s' % ' '.join(boxes))
    if boxes[:3] != ['arrows'] * 3 or boxes[3:] != ['uniform'] * (steps - 3):
        failures.append('the compass is not lit for the first three steps and dark after them')
    for failure in failures:
        print('FAIL', failure)
    print('FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
