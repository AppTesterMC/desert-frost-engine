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

While a scripted scene runs the DOS programs give a click anywhere to the
scene, on the panel too (CD d89b-d8ab, floppy d288-d29b). A second run taps
the compass, the head and the book instead of " Continue...", and presses an
arrow key: it must hear the same lines, end the scene and walk nowhere.
The game files are the user's own; the pictures stay in the output folder.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops

from check_floppy_battle_compass import box_state
import dune_dat
import dune_sprite_sheet

KISSES = ((0, 78, 33), (1, 26, 4))
STEPS = 8
ROW = 'click left 160 163\n'  # " Continue..."
# Compass down, the head's edge, compass up, the book, compass right, an arrow
# key (nothing) and compass left, compass down, compass up.
PANEL = ['click left 275 189\n', 'click left 160 155\n', 'click left 275 167\n', 'click left 47 166\n',
         'click left 289 177\n', 'key DOWN\nwait 1000\nclick left 260 177\n', 'click left 275 189\n', 'click left 275 167\n']


def play(engine, data, out, clicks):
    """Run the love scene with one click a step; return the log."""
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    (out / 'input.script').write_text('wait 3000\n' + ''.join(
        'checkpoint s%d\n%swait 2000\n' % (i, clicks[i]) for i in range(STEPS)) + 'quit\n')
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
    return log.read_text(errors='replace') if log.exists() else ''


def heard(log):
    """The lines heard, and the scene's end."""
    return [line for line in log.splitlines() if line.startswith(('Dialogue: entry', 'Scene: over'))]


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
    parser.add_argument('engine', help='the engine binary')
    parser.add_argument('output', help='new folder for the runs and their pictures; must not exist')
    parser.add_argument('--data', required=True, help='the floppy folder, or the folder with the CD files')
    args = parser.parse_args()
    engine = Path(args.engine).resolve()
    out = Path(args.output).resolve()
    data = Path(args.data).resolve()
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error('output already exists: %s' % out)
    if (data / 'DUNE.DAT').exists():
        sheet = dune_dat.Dat(data / 'DUNE.DAT').load('CHANKISS.HSQ')
    else:
        sheet = dune_dat.load_file(data / 'CHANKISS.HSQ')
    log = play(engine, data, out, [ROW] * STEPS)
    failures = []
    if 'Scene: script 0x1313 starts' not in log:
        failures.append('the love scene did not start')
    tapped = play(engine, data, out / 'panel', PANEL)
    if heard(tapped) != heard(log) or 'Scene: over' not in heard(tapped):
        failures.append('taps on the panel do not go through the scene as " Continue..." does')
    if 'Desert: counted step' in tapped or 'walks back' in tapped:
        failures.append('a tap or an arrow key walked in the middle of the scene')
    best = [0.0, 0.0]
    for i in range(STEPS):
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
             for i in range(STEPS)]
    print('compass at the steps: %s' % ' '.join(boxes))
    if boxes[:3] != ['arrows'] * 3 or boxes[3:] != ['uniform'] * (STEPS - 3):
        failures.append('the compass is not lit for the first three steps and dark after them')
    for failure in failures:
        print('FAIL', failure)
    print('FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
