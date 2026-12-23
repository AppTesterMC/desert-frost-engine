#!/usr/bin/env python3
"""Check who the DOS floppy engine lists in a room against the original.

Each case loads a hash-checked original floppy save supplied by the user and
walks there with ordinary clicks in the fast-capture harness. The expected
rows were read from the original executable replayed from the same save
(see FINDINGS "Floppy room people: chiefs, forts and the captain").
This does not establish real-time pacing or whole-campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

CASES = {
    # Chapter-16 Log 1: the hired prospector troop stands at Carthag-Timin.
    'prospector': {
        'script': 'floppy-room-commands-prospector.script',
        'sha256': '79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030',
        'expected': (
            'Travel: to place 11',
            'Room rows: [SEE DUNE MAP] [Prospector Chief] [STILGAR, Fremen leader] [HARAH]',
            'command Prospector Chief',
            'We are the spice prospecters.',
        ),
        'summary': 'the prospectors\' chief is listed as Prospector Chief',
    },
    # Original save made at the front of the held Arrakeen-Timin fortress.
    'held-fort': {
        'script': 'floppy-room-commands-held-fort.script',
        'sha256': 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447',
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief]',
            'command Fremen Chief',
            "We've won the battle, Muad'Dib.",
            'Room 3 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen] [Fremen Chief]',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'command Fremen Chief',
            'These Harkonnens... they caught us.',
        ),
        'summary': 'the chiefs wait in room 2, the freed slaves and the held troop in room 3',
    },
    'held-fort-rally': {
        'script': 'floppy-room-commands-held-fort-rally.script',
        'sha256': 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447',
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'Talk command: " RALLY ME "',
            'These Harkonnens have despised us',
            'Troops: troop 30 rallied',
            'Tap: conversation page',
            'Me and my men are so grateful to you for having freed us.',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief]',
        ),
        'summary': 'the freed slaves rally, go on with their topic and stand as the second chief',
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, required=True, help='folder holding the original DUNE21S1.SAV')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    saves = args.saves.resolve(strict=True)
    seed = saves / 'DUNE21S1.SAV'
    if not seed.is_file():
        parser.error('saves needs DUNE21S1.SAV')
    if hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
        parser.error('slot 1 does not match the retained original save for this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    shutil.copyfile(seed, out / 'saves' / seed.name)
    script = root / 'tests/regression' / case['script']
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode == 0 or log_path.is_file():
            break
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position = 0
    missing = []
    for part in case['expected']:
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    if result.returncode or missing:
        print(f'FAIL {args.case}: engine exit {result.returncode}; missing or out of order {missing}; artifacts: {out}',
              file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
