#!/usr/bin/env python3
"""Check the recruitment bonus of the DOS floppy against the original.

The case recruits the prospectors (troop 3) at Carthag-Timin with ordinary
clicks, from the original chapter-2 save (DUNE21S1.SAV, checked by SHA-256),
and saves the game. Recruiting them adds 0x18 to their motivation (record
byte 0x15, ds:08f5) and to ds:36 (floppy CS:a0e7-a0f5). The saved game's troop
and place tables must equal the original's chapter-3 data segment at the
recruitment (c3-13-timin-work, whose troop table equals c3-14-timin-room).

The expected values were read from the original's dumps; the code is at
CS:a0e7. This does not establish real-time pacing or the CD and Amiga releases.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import dune_save_patch

CHAPTER2_SAVE_SHA256 = '287b3fd5cf8cb3a3abb5a67c963a15addeb684835a7c1ab041e697ddd4672add'
# Troop and place tables of the original's chapter-3 data segment at Timin's
# room, as hashed by the reviewers (c3-13-timin-work = c3-14-timin-room).
ORIGINAL_TROOPS_SHA256 = '6772df0eac530eb4f4e332a6296d568c2fd6d04991fff44e2db3fca54e21c298'
ORIGINAL_PLACES_SHA256 = 'e7b9b882b7e23e0841fce3858eac1c60b92e957b3df6fa9e7871fedf01361b91'
DS_SIZE = 4718

CASES = {
    'prospectors-motivation': {
        'script': 'floppy-recruit-prospectors.script',
        'summary': 'the prospectors gain 0x18 motivation and ds:36 on recruitment (RP-3)',
    },
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_ds(path):
    body = dune_save_patch.unpack(Path(path).read_bytes())
    return bytes(body[len(body) - DS_SIZE:])


def run_engine(engine, data, out, script, save_name, save_path):
    saves = out / 'saves'
    saves.mkdir(parents=True)
    (out / 'frames').mkdir()
    (saves / save_name).write_bytes(Path(save_path).read_bytes())
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\n'
                      'savepath=' + str(saves) + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = saves / 'dune-ios.log'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    result = None
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode == 0 or log_path.is_file():
            break
    return result.returncode


def check_prospectors(args, out, case):
    code = run_engine(args.engine, args.game_data, out, args.scripts / case['script'],
                      'DUNE21S1.SAV', args.chapter2_save)
    problems = []
    if code:
        problems.append(f'engine exit {code}')
    saved = out / 'saves' / 'DUNE21S2.SAV'
    if not saved.is_file():
        problems.append('no game saved to DUNE21S2.SAV')
        return problems
    ds = read_ds(saved)
    troops = ds[0x8aa:0x8aa + 27 * 68]
    places = ds[0x100:0x100 + 28 * 70]
    if ds[0x8f5] != 0x28:
        problems.append(f'troop 3 motivation {ds[0x8f5]:#x}, not 0x28')
    if ds[0x36] != 0x28:
        problems.append(f'ds:36 {ds[0x36]:#x}, not 0x28')
    if hashlib.sha256(troops).hexdigest() != ORIGINAL_TROOPS_SHA256:
        problems.append('troop table differs from the original chapter-3 table')
    if hashlib.sha256(places).hexdigest() != ORIGINAL_PLACES_SHA256:
        problems.append('place table differs from the original chapter-3 table')
    return problems


RUNNERS = {
    'prospectors-motivation': check_prospectors,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('case', choices=sorted(CASES) + ['all'])
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the DOS floppy data folder')
    parser.add_argument('--chapter2-save', type=Path, required=True,
                        help='the original chapter-2 DUNE21S1.SAV (floppy)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    args.scripts = Path(__file__).resolve().parents[1] / 'tests/regression'
    args.engine = args.engine.resolve(strict=True)
    args.game_data = args.game_data.resolve(strict=True)
    args.chapter2_save = args.chapter2_save.resolve(strict=True)
    if sha256(args.chapter2_save) != CHAPTER2_SAVE_SHA256:
        parser.error('the chapter-2 save does not match the retained original')
    names = sorted(CASES) if args.case == 'all' else [args.case]
    failed = []
    base = args.out.resolve()
    base.mkdir(parents=True, exist_ok=False)
    for name in names:
        case = CASES[name]
        out = base / name
        out.mkdir()
        problems = RUNNERS[name](args, out, case)
        if problems:
            failed.append(name)
            print(f'FAIL {name}: {"; ".join(problems)}; artifacts: {out}', file=sys.stderr)
        else:
            print(f'PASS {name}: {case["summary"]}; artifacts: {out}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
