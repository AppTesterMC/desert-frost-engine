#!/usr/bin/env python3
"""Check the DOS CD's room taps that the floppy already has.

Every case starts from the original CD program's own new-game save
(DUNE37S0.SAV, checked by SHA-256), loaded as Log 1 in a real-time run (the
Duke's lines are read first in the front cases). The rules come from the CD
code, which was read; the original program was not run.

- orni: the palace front (room 1, four compass steps down from the throne
  room), a tap at (250, 110), in the parked ornithopter's 78 x 60 area
  (CD 92ab-92c5, pad (202, 73) from seg000:3a95). The cockpit must open.
- exit: the same room, a tap at (100, 60), outside that area: the UP exit
  (CD 9263-927e, jmp 3f15) must take Paul into room 2.
- person: the throne room, a tap at (216, 123), 30 px right of and 70 px
  below the Duke's anchor (186, 53): the CD's box is 32 x 80 from the anchor
  plus (1, 1) (CD 9285-92a9), not the frame's size, so the Duke must answer.

Each case must pass on the DOS CD and fail on an engine without the rule.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import dune_save_patch

DATA_BYTES = 4705
SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
CASES = {
    'orni': ('cd-room-taps-front.script', ('Tap: room 1 view at (250, 110)', 'Cockpit: select destination')),
    'exit': ('cd-room-taps-exit.script', ('Tap: room 1 view at (100, 60)', 'Room 2 of place 0')),
    'person': ('cd-room-taps-person.script', ('Tap: room 10 view at (216, 123) -> DUKE LETO ATREIDES',)),
}


def run_case(name, engine, data, packed, out):
    script_name, expected = CASES[name]
    saves = out / 'saves'
    saves.mkdir(parents=True)
    (out / 'frames').mkdir()
    (saves / 'DUNE37S1.SAV').write_bytes(packed)
    script = Path(__file__).resolve().parents[1] / 'tests/regression' / script_name
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_real_time=1\nsavepath=' + str(saves) + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = saves / 'dune-ios.log'
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=400)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position, wrong = 0, []
    if result.returncode:
        wrong.append(f'engine exit {result.returncode}')
    for part in expected:
        found = log.find(part, position)
        if found < 0:
            wrong.append(f'missing or out of order: {part}')
            break
        position = found + len(part)
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--original-save', type=Path, required=True, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--cases', nargs='*', default=sorted(CASES), choices=sorted(CASES), help='the cases to run (default: all)')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    packed = args.original_save.read_bytes()
    if hashlib.sha256(packed).hexdigest() != SAVE_SHA256:
        parser.error('unexpected original save')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    failures = []
    for name in args.cases:
        problems = run_case(name, engine, data, packed, out / name)
        if problems:
            failures.append(f'{name}: ' + '; '.join(problems))
    if failures:
        print('FAIL cd room taps: ' + ' | '.join(failures) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd room taps ({", ".join(args.cases)}): the parked ornithopter opens the cockpit, the UP exit '
          f'takes Paul in, and the Duke answers a tap beside his narrow figure; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
