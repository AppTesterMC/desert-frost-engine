#!/usr/bin/env python3
"""The DOS game over (floppy 10e7, CD 0d8e): videos, plate and menu rows.

dune_story_setup=water-of-life ends with Paul drinking below charisma 100
(ending code 3). The script then taps " WHAT ? " (CD), LOAD GAME and its
way back, EXIT GAME and NO, and RESTART GAME. The death song (WORMSUIT) plays
from the death on and the game's own song comes back with the new game
(floppy ab1a). On the CD DEAD.HNM plays at the death and DEAD2.HNM on the
way out (floppy 10e7-1105, CD b3b0). The floppy has three rows and no
videos: its death animation runs over the sky, 25 frames that end in the
plate, and 24 backwards on the way out (floppy 11d0, b28d, 1199). A second
run loads an original save from the game over, which takes the same way out.

Usage: check_dos_game_over.py ENGINE OUTPUT_DIR
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

RESTART, LOAD, EXIT, WHAT = 163, 171, 179, 187  # the panel's command rows
CONFIG = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1', 'dune_no_music=0',
          'dune_story_setup=water-of-life']
# The way out of the game over, and an original save to load there (copied to
# the load list's first log, which is file 1).
OUT = {'floppy': 'Ending: the death animation, 24 frames backwards', 'cd': 'Ending: DEAD2.HNM shown, 25 frames'}
SAVES = {'floppy': harness.captures() / 'chapters/ch02/saves/DUNE21S1.SAV',
         'cd': Path(os.environ.get('DUNE_CD_SAVE', harness.captures().parent / 'C/DUNECD/DUNE37S0.SAV'))}


def in_order(log, texts):
    at = 0
    for text in texts:
        found = log.find(text, at)
        if found < 0:
            return text
        at = found + len(text)
    return None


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
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / release, release, script(release), CONFIG)
        wanted = ['Story: Paul drinks the Water of Life and dies', 'Ending: LOAD GAME', 'Ending: EXIT GAME',
                  'Ending: RESTART GAME']
        if release == 'cd':
            wanted += ['Ending: DEAD.HNM shown, 25 frames', 'Ending: WHAT ?', 'Ending: DEAD2.HNM shown, 25 frames']
        else:
            wanted += ['Ending: the death animation, 25 frames', OUT[release]]
        problems = ['no "%s" in the log' % text for text in wanted if text not in log]
        missing = in_order(log, ['Story: Paul drinks', 'Music: WORMSUIT.HSQ started', 'Ending: RESTART GAME',
                                 OUT[release], 'Music: ARRAKIS.HSQ started'])
        if missing:
            problems.append('death song and way out: no "%s" where expected' % missing)
        if release == 'floppy' and 'DEAD.HNM' in log:
            problems.append('the floppy played DEAD.HNM')
        shown = ('death', 'death-back') if release == 'floppy' else ()
        missing = [name for name in ('plate', 'load', 'back', 'exit', 'no', 'restarted') + shown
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
            # The plate is the animation's last picture, not its first one.
            if release == 'floppy' and plate.crop((0, 0, 320, 152)).tobytes() == \
                    picture('death').crop((0, 0, 320, 152)).tobytes():
                problems.append('the plate is the picture from the middle of the animation')
        failed |= bool(problems)
        print('%s game over %s: %s' % ('FAIL' if problems else 'PASS', release, '; '.join(problems) or
              'death song, plate, rows, LOAD, EXIT/NO and RESTART, ' +
              ('DEAD.HNM and DEAD2.HNM' if release == 'cd' else 'the animation forwards and backwards')))
        with tempfile.TemporaryDirectory() as saves:
            shutil.copy(SAVES[release], Path(saves) / SAVES[release].name.replace('S0.', 'S1.'))
            log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / (release + '-load'), release,
                                      ['wait 15000', 'click left 160 %d' % LOAD, 'wait 1500',
                                       'click left 160 %d' % RESTART, 'wait 6000', 'checkpoint loaded', 'quit'],
                                      CONFIG, saves=saves)
        missing = in_order(log, ['Ending: LOAD GAME', OUT[release], 'Saves: slot 0 loaded', 'Music: ARRAKIS.HSQ started'])
        failed |= bool(missing)
        print('%s loading from the game over, %s%s' % ('FAIL' if missing else 'PASS', release,
              ': no "%s" where expected' % missing if missing else ''))
    if failed:
        raise SystemExit(1)


main()
