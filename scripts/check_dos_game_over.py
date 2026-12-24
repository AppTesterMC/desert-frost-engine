#!/usr/bin/env python3
"""The DOS game over (floppy 10e7, CD 0d8e): videos, plate and menu rows.

dune_story_setup=water-of-life ends with Paul drinking below charisma 100
(ending code 3). The script then taps " WHAT ? " (CD), LOAD GAME and its
way back, EXIT GAME and NO, and RESTART GAME. On the CD DEAD.HNM plays at
the death and DEAD2.HNM at RESTART; the floppy has neither and three rows.

Usage: check_dos_game_over.py ENGINE OUTPUT_DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

RESTART, LOAD, EXIT, WHAT = 163, 171, 179, 187  # the panel's command rows


def script(release):
    tap = lambda row: ['click left 160 %d' % row, 'wait 1500']
    lines = ['wait 15000', 'checkpoint plate']
    if release == 'cd':
        lines += tap(WHAT) + ['checkpoint what']
    lines += tap(LOAD) + ['checkpoint load']
    lines += tap(195)  # the load list's Cancel, its fifth row
    lines += ['checkpoint back'] + tap(EXIT) + ['checkpoint exit'] + tap(LOAD) + ['checkpoint no']
    lines += tap(RESTART) + ['wait 6000', 'checkpoint restarted', 'quit']
    return lines


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    failed = False
    for release in ('floppy', 'cd'):
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / release, release, script(release),
                                  ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1',
                                   'dune_story_setup=water-of-life'])
        wanted = ['Story: Paul drinks the Water of Life and dies', 'Ending: LOAD GAME', 'Ending: EXIT GAME',
                  'Ending: RESTART GAME']
        if release == 'cd':
            wanted += ['Ending: DEAD.HNM shown, 25 frames', 'Ending: WHAT ?', 'Ending: DEAD2.HNM shown, 25 frames']
        problems = ['no "%s" in the log' % text for text in wanted if text not in log]
        if release == 'floppy' and 'DEAD.HNM' in log:
            problems.append('the floppy played DEAD.HNM')
        missing = [name for name in ('plate', 'load', 'back', 'exit', 'no', 'restarted')
                   if not (frames / (name + '.png')).exists()]
        problems += ['no picture %s' % name for name in missing]
        if not missing:
            from PIL import Image
            picture = lambda name: Image.open(frames / (name + '.png')).convert('RGB').resize((320, 200))
            plate = picture('plate')
            if picture('back').crop((0, 0, 320, 152)).tobytes() != plate.crop((0, 0, 320, 152)).tobytes():
                problems.append('the plate changed under the menus')
            # RESTART below only works from the menu, so NO led back to it.
            if picture('restarted').tobytes() == plate.tobytes():
                problems.append('RESTART left the plate up')
        failed |= bool(problems)
        print('%s game over %s: %s' % ('FAIL' if problems else 'PASS', release, '; '.join(problems) or
              'plate, rows, LOAD, EXIT/NO and RESTART' + (', DEAD.HNM and DEAD2.HNM' if release == 'cd' else '')))
    if failed:
        raise SystemExit(1)


main()
