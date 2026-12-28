#!/usr/bin/env python3
"""Check that the DOS floppy writes the original's two "last entering" logs.

The original (floppy CS:41d3-4208, CD 3f72-3fa7) saves on a step through a
door: log 3 when Paul stands in the landing view (ds:0b == 1), and log 4 on
the first step inside a place whose visited bit (status +0x0a, 0x10) is not
yet set, after setting it. From a new game Paul walks out of the palace,
flies to Carthag-Tuek and steps into the sietch: both logs are written, the
first with the bit still clear and the second with it set. He steps out and in
again: only log 3 is written. A second engine run loads "LAST ENTERING NEW
SIETCH" through the game's own menu.
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

import dune_save_patch

SEGMENT = 4718              # the floppy's data segment, last in a save's body
RECORD = 0x100 + 12 * 28    # Carthag-Tuek's location record
LOG3, LOG4 = 'DUNE21S3.SAV', 'DUNE21S4.SAV'

# Down four doors to the palace's landing view, the ornithopter, Carthag-Tuek,
# then the compass up: into the sietch.
ARRIVE = (['wait 3000'] + ['click left 275 189', 'wait 2500'] * 4 +
          ['click left 160 171', 'wait 3000', 'click left 181 102', 'wait 8000',
           'click left 275 164', 'wait 4000'])
AGAIN = ['click left 275 189', 'wait 3000', 'click left 275 164', 'wait 4000']
# SEE DUNE MAP, the globe, LOAD GAME, the fourth row.
LOAD = ['wait 3000', 'click left 160 163', 'wait 1000', 'click left 35 176', 'wait 1000',
        'click left 160 187', 'wait 1000', 'click left 160 187', 'wait 2000']


def run(engine, data, out, saves, name, steps):
    case = out / name
    case.mkdir()
    script = case / 'input.script'
    script.write_text('\n'.join(steps + ['quit']) + '\n')
    config = case / 'game.ini'
    config.write_text('[scummvm]\ndune_intro_start=99\ndune_floppy_start=99\ndune_language=1\n'
                      'dune_no_music=1\ndune_rng_seed=1\nmute=true\n'
                      f'savepath={saves}\ndune_checkpoint_dir={case}\ndune_input={script}\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = saves / 'dune-ios.log'
    log_path.unlink(missing_ok=True)
    with (case / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                 '--path=' + str(data), 'dune:dune'],
                                cwd=case, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    (case / 'engine.log').write_text(log)
    return result.returncode, log


def in_order(log, parts):
    position = 0
    for part in parts:
        found = log.find(part, position)
        if found < 0:
            return [f'log: missing or out of order "{part}"']
        position = found + len(part)
    return []


def state(path):
    """(room, visited, first-entry flag) of a floppy save."""
    segment = dune_save_patch.unpack(path.read_bytes())[-SEGMENT:]
    assert struct.unpack_from('<H', segment, 0x114e)[0] == RECORD, 'Paul is not at Carthag-Tuek'
    return segment[4], bool(segment[RECORD + 10] & 0x10), segment[0x26]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy release')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    wrong = []
    entering = f'Saves: {LOG3} written'
    sietch = f'Saves: {LOG4} written'
    for name, steps, parts in (
            ('first', ARRIVE, ['Room 1 of place 12', entering, sietch, 'Room 2 of place 12']),
            ('again', ARRIVE + AGAIN, [sietch, 'Room 1 of place 12', entering, 'Room 2 of place 12'])):
        saves = out / f'saves-{name}'
        saves.mkdir()
        code, log = run(engine, data, out, saves, name, steps)
        if code:
            wrong.append(f'{name}: engine exit {code}')
        wrong += [f'{name}: {w}' for w in in_order(log, parts)]
        if log.count(sietch) != 1:
            wrong.append(f'{name}: log 4 written {log.count(sietch)} times, not once')
        if not (saves / LOG3).is_file() or not (saves / LOG4).is_file():
            wrong.append(f'{name}: a log is missing')
            continue
        # The room in the file is the one the step started from.
        expected3 = (1, name == 'again', 0)
        if state(saves / LOG3) != expected3:
            wrong.append(f'{name}: log 3 holds {state(saves / LOG3)}, expected {expected3}')
        if state(saves / LOG4) != (1, True, 0xff):
            wrong.append(f'{name}: log 4 holds {state(saves / LOG4)}, expected (1, True, 255)')
    saves = out / 'saves-again'
    if (saves / LOG4).is_file():
        code, log = run(engine, data, out, saves, 'load', LOAD)
        if code:
            wrong.append(f'load: engine exit {code}')
        wrong += [f'load: {w}' for w in in_order(log, ['Saves: slot 3 loaded', 'Room 1 of place 12'])]
    if wrong:
        print('FAIL autosaves: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS autosaves: both "last entering" logs are written where the original writes them; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
