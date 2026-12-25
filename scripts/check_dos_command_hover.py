#!/usr/bin/env python3
"""Check the command row under the mouse pointer on the DOS releases.

The original draws the command row under the pointer inverted: a light bar
with dark letters (every picture of the original taken with the pointer over
a row: explore-03, explore-05, explore-16, explore-45). The inversion is the
pointer's alone: the row goes back to its own state when the pointer leaves it
(explore-45 and explore-46: Cancel is lit under the pointer and normal after
it). A greyed row, an empty row or the view lights nothing. A row the menu
itself has lit (a topic, a chosen destination) stays lit. FINDINGS.md, "The
command row under the pointer", has the addresses.

The book is the test: its command rows are ALL TOPICS, an enabled topic (row 1),
and greyed topics (row 3 on both releases); the floppy's book has no Close book
row, so the book icon closes it. The engine opens it, then

    mouse    the pointer over row 1 lights that row; over the greyed row 3
             the row left goes back to its own state; off the box (the view)
             the same; a tap on row 0 shows topic 0; a tap on row 1 shows topic
             1; the book icon turns the book back to the cover.
    touch    dune_touchscreen=1 (a touch screen: no pointer): a move over row 0
             lights nothing; the taps still show topic 1 and turn the book
             back to the cover.

Each picture is read as the brightness of the left margin of the row's band
(x 93 to 96, the rows 159 + 8 r + 1 to 159 + 8 r + 7): a lit band is about 110,
an unlit one about 50 (the original's pictures). The engine's log lines
"Command: row N lit under the pointer" and "Book: topic N" / "Book: closed"
are checked too.

Every row menu lights (floppy cff3-d04f): before the book the map is opened
(checkpoint map-row0, its one row). Row r is hit where
159 + 8 r < y <= 167 + 8 r (d009-d011): in the book y = 167 is still row 0 and
y = 168 row 1 (checkpoints edge-row0 and edge-row1).

--data takes the folder with the DOS data (the floppy's, or the CD's with
--cd). Only the engine is run: no original, no save.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

ROW_TOP = 159
ROW_HEIGHT = 8
LIT_MIN = 85  # the mean brightness of a lit band's margin is above this, an unlit one's below

OPEN_BOOK = 'click left 48 166\nwait 500\n'
# SEE DUNE MAP, the pointer on the map's row, EXIT MAPS.
MAP = ('click left 160 163\nwait 3000\nmove 160 167\nwait 40\ncheckpoint map-row0\n'
       'click left 160 163\nwait 3000\n')


def icon_turned_back(run):
    """Whether the tap on the book icon (35,176) showed the cover again. While
    the book is open the point is on its left page picture, which turns back
    (floppy CS:af74, CD afc7); the panel's own book record is off (CD af26)."""
    return 'Book: back to the cover' in run.log and run.log.count('Book: opened') == 1

PARK = 'move 319 199\nwait 20\n'


def picture(path):
    with Image.open(path) as image:
        return image.convert('RGB')


def lit_rows(path):
    """Which of the five command rows has its bar lit in a checkpoint picture."""
    if not path.is_file():
        return None
    image = picture(path)
    if image.size != (320, 200):
        return None
    lit = []
    for row in range(5):
        top = ROW_TOP + ROW_HEIGHT * row
        margin = image.crop((93, top + 1, 97, top + ROW_HEIGHT))
        pixels = list(margin.get_flattened_data()) if hasattr(margin, 'get_flattened_data') else list(margin.getdata())
        mean = sum(sum(p) for p in pixels) / (3.0 * len(pixels))
        lit.append(mean > LIT_MIN)
    return lit


class Run:
    """One engine run on the DOS data with its own save folder and input script."""

    def __init__(self, engine, data, out, script, extra):
        self.out = out
        (out / 'saves').mkdir(parents=True)
        (out / 'frames').mkdir()
        (out / 'input.script').write_text(script + 'quit\n')
        config = out / 'game.ini'
        config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                          'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                          'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                          'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                          'dune_input=' + str(out / 'input.script') + '\n' + extra)
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
        log = out / 'saves' / 'dune-ios.log'
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        for audio in out.rglob('audio.raw'):
            audio.unlink()
        self.code = result.returncode
        self.log = log.read_text(errors='replace') if log.is_file() else ''

    def lit(self, name):
        return lit_rows(self.out / 'frames' / (name + '.png'))


def mouse_script():
    # Row 1 is an enabled topic on both releases (floppy TOPIC: POLITICS, CD TOPIC: PAUL
    # ON DUNE); row 3 is greyed on both (floppy and CD: TOPIC: SPICE or THE FREMEN).
    return ('wait 15000\n' + MAP + OPEN_BOOK +
            'move 160 167\nwait 40\ncheckpoint edge-row0\n'
            'move 160 168\nwait 40\ncheckpoint edge-row1\n'
            'move 160 171\nwait 40\ncheckpoint hover-row1\n'
            'move 160 187\nwait 40\ncheckpoint hover-greyed\n'
            'move 160 80\nwait 40\ncheckpoint hover-left\n'
            'click left 160 163\nwait 400\ncheckpoint tap-row0\n'
            'click left 160 171\nwait 400\ncheckpoint tap-row1\n' + PARK +
            'click left 35 176\nwait 400\ncheckpoint tap-close\n' + PARK)


def touch_script():
    return ('wait 15000\n' + MAP + OPEN_BOOK +
            'click left 160 171\nwait 400\ncheckpoint tap-row1\n'
            'move 160 163\nwait 40\ncheckpoint touch-move\n' + PARK +
            'click left 35 176\nwait 400\ncheckpoint tap-close\n' + PARK)


def expect(wrong, what, condition):
    if not condition:
        wrong.append(what)


def check_mouse(run):
    wrong = []
    expect(wrong, 'engine exit %d' % run.code, run.code == 0)
    for row, name in ((0, 'map-row0'), (0, 'edge-row0'), (1, 'edge-row1')):
        lit = run.lit(name)
        expect(wrong, 'row %d is not the one lit at %s (%s)' % (row, name, lit), lit is not None and lit[row])
    row1 = run.lit('hover-row1')
    expect(wrong, 'hover-row1 has no picture', row1 is not None)
    if row1 is not None:
        expect(wrong, 'pointer over an enabled row: that row is not lit (%s)' % row1, row1[1])
    greyed = run.lit('hover-greyed')
    left = run.lit('hover-left')
    if greyed is not None and left is not None:
        expect(wrong, 'pointer over the greyed row lights a row (%s)' % greyed, not greyed[1] and not greyed[3])
        expect(wrong, 'the row left is not back to its own state (%s / %s)' % (greyed, left), greyed == left)
    tap0 = run.lit('tap-row0')
    if tap0 is not None:
        expect(wrong, 'tap on the topic 0 row: that row is not lit (%s)' % tap0, tap0[0] and not tap0[1])
    expect(wrong, 'no "Command: row 1" log line', 'Command: row 1 lit under the pointer' in run.log)
    expect(wrong, 'no "Command: row 0" log line after the tap', 'Command: row 0 lit under the pointer' in run.log)
    expect(wrong, 'the book did not show topic 0 after the tap', 'Book: topic 0' in run.log)
    expect(wrong, 'the book did not show topic 1 after the tap on row 1', 'Book: topic 1' in run.log)
    expect(wrong, 'the book icon did not take the book back to the cover', icon_turned_back(run))
    return wrong


def check_touch(run):
    wrong = []
    expect(wrong, 'engine exit %d' % run.code, run.code == 0)
    mapped = run.lit('map-row0')
    if mapped is not None:
        expect(wrong, 'a touch screen lit a row of the map under a move (%s)' % mapped, not any(mapped))
    moved = run.lit('touch-move')
    if moved is not None:
        expect(wrong, 'a touch screen lit row 0 under a move (%s)' % moved, not moved[0])
    expect(wrong, 'a touch screen logged a hover', 'lit under the pointer' not in run.log)
    expect(wrong, 'the tap on TOPIC row 1 did not show topic 1', 'Book: topic 1' in run.log)
    expect(wrong, 'the book icon did not take the book back to the cover on a touch screen', icon_turned_back(run))
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, default=Path.home() / 'Cryogenic-local/data/floppy',
                        help='the floppy folder (default) or the CD folder with --cd')
    parser.add_argument('--out', type=Path, required=True, help='new directory for the runs')
    parser.add_argument('--cd', action='store_true', help='the CD data folder')
    args = parser.parse_args()
    if args.out.exists():
        print('the output folder exists: %s' % args.out, file=sys.stderr)
        return 2
    args.out.mkdir(parents=True)
    failures = []
    for name, script, extra, check in (
            ('mouse', mouse_script(), '', check_mouse),
            ('touch', touch_script(), 'dune_touchscreen=1\n', check_touch)):
        out = args.out / name
        run = Run(args.engine, args.data, out, script, extra)
        wrong = check(run)
        print('%-6s %s' % (name, 'PASS' if not wrong else 'FAIL'))
        for line in wrong:
            print('       ' + line)
        failures += wrong
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
