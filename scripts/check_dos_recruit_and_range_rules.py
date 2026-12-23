#!/usr/bin/env python3
"""Check three game rules of the DOS floppy and the Amiga against the original.

Each case loads or stages a hash-checked save and walks there with ordinary
clicks in the fast-capture harness, then reads the log or the saved game.

- prospectors-motivation (recruitment bonus, floppy): recruiting the
  prospectors (troop 3) at Carthag-Timin adds 0x18 to their motivation
  (record byte 0x15, ds:08f5) and to ds:36 (CS:a0e7-a0f5). The saved game's
  troop and place tables must equal the original's chapter-3 data segment at
  the recruitment (c3-13-timin-work, whose troop table equals c3-14-timin-room).
- captain-seam (nearest fort, floppy): the captain's nearest-place search takes
  the longitude difference as a signed 16-bit value (CS:604a-6064). On the
  staged save he must say sentence 146 (the fort is 14 cells away), not
  sentence 145, "In this area, there are no fortresses...".
- captain-amiga-direction (compass words, Amiga): the captain's fort sentence
  names the direction with COMMAND2 0xce (Amiga 0ccba-0ccf2, 079ce), so it
  reads "westwards", not "an orni". The CD keeps 0xda and is not checked here.

--chapter2-save is the original DUNE21S1.SAV of chapter 2; --held-fort-save
is the retained original save made in the held fortress; --amiga-save is a
staged Amiga save. Each is checked against its SHA-256 before use. The
captain states are staged from the held fortress save and are constructed,
not states the original reached.

The expected values were read from the original's dumps and routines (the
chapter-3 data segment dumps; CS:a0e7; CS:604a run in an 8086 interpreter on
captured memory; the Amiga program's code). Only the DOS floppy and the Amiga
captain were replayed. This does not establish real-time pacing, the CD, the
Amiga's recruitment bonus, or whole-campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import dune_save_patch

CHAPTER2_SAVE_SHA256 = '287b3fd5cf8cb3a3abb5a67c963a15addeb684835a7c1ab041e697ddd4672add'
HELD_FORT_SAVE_SHA256 = 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447'
AMIGA_SAVE = 'c013036727a8ae0cd38959281711a504c7e28e3d2cd60796a5b68bdf63c82fdb'
# The held-fortress save with the seam state staged (CS:bba..., ds:48a, ds:56a
# and the troop 31 record); the same bytes as the constructed state in FINDINGS.
SEAM_PATCH = ((0xbba, (0x1f,)), (0xbd5, (0x00,)), (0xbd7, (0xb0,)), (0xbd8, (0x54, 0x01)),
              (0xbe0, (0xd4, 0x04)), (0x48a, (0x00,)), (0x56a, (0x00,)))
SEAM_SHA256 = '194c838a74189bdc0d2de15931edfe90a7453c9a7fbfa1938f38a7fca7cf544f'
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
    'captain-seam': {
        'script': 'floppy-captain-map-edge.script',
        'summary': 'the captain finds the fort across the longitude seam (RP-8)',
    },
    'captain-amiga-direction': {
        'script': 'floppy-captain-map-edge.script',
        'summary': 'the Amiga captain names the direction with 0xce (RP-13)',
    },
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_ds(path):
    body = dune_save_patch.unpack(Path(path).read_bytes())
    return bytes(body[len(body) - DS_SIZE:])


def staged_seam(source, out):
    packed = Path(source).read_bytes()
    body = bytearray(dune_save_patch.unpack(packed))
    base = len(body) - DS_SIZE
    for offset, values in SEAM_PATCH:
        body[base + offset:base + offset + len(values)] = bytes(values)
    data = dune_save_patch.pack(body, packed)
    if hashlib.sha256(data).hexdigest() != SEAM_SHA256:
        raise SystemExit('the staged seam save differs from the one replayed in the original')
    out.write_bytes(data)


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
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    return result.returncode, log


def check_prospectors(args, out, case):
    code, log = run_engine(args.engine, args.game_data, out, args.scripts / case['script'],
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
    motivation = ds[0x8f5]
    if motivation != 0x28:
        problems.append(f'troop 3 motivation {motivation:#x}, not 0x28')
    if ds[0x36] != 0x28:
        problems.append(f'ds:36 {ds[0x36]:#x}, not 0x28')
    if hashlib.sha256(troops).hexdigest() != ORIGINAL_TROOPS_SHA256:
        problems.append('troop table differs from the original chapter-3 table')
    if hashlib.sha256(places).hexdigest() != ORIGINAL_PLACES_SHA256:
        problems.append('place table differs from the original chapter-3 table')
    return problems


def check_seam(args, out, case):
    staged = out / 'staged-seam.SAV'
    staged_seam(args.held_fort_save, staged)
    code, log = run_engine(args.engine, args.game_data, out, args.scripts / case['script'],
                           'DUNE21S1.SAV', staged)
    problems = []
    if code:
        problems.append(f'engine exit {code}')
    for part in ('Dialogue: entry 3162, condition 433, sentence 146, action 8',):
        if part not in log:
            problems.append(f'missing {part!r}')
    # The log cuts a line at 60 characters, so the probe is the line's start.
    for part in ('In this area, there are no fortresses',):
        if part in log:
            problems.append(f'unexpected {part!r}')
    return problems


def check_amiga(args, out, case):
    code, log = run_engine(args.engine, args.amiga_data, out, args.scripts / case['script'],
                           'DUNEAMS1.SAV', args.amiga_save)
    problems = []
    if code:
        problems.append(f'engine exit {code}')
    for part in ('Dialogue: entry 3170, condition 435, sentence 146, action 8',
                 'There is a fortress not very far westwards, called'):
        if part not in log:
            problems.append(f'missing {part!r}')
    if 'not very far an orni' in log:
        problems.append("unexpected 'not very far an orni'")
    return problems


RUNNERS = {
    'prospectors-motivation': check_prospectors,
    'captain-seam': check_seam,
    'captain-amiga-direction': check_amiga,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('case', choices=sorted(CASES) + ['all'])
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the DOS floppy data folder')
    parser.add_argument('--amiga-data', type=Path, help='the Amiga data folder (captain-amiga-direction)')
    parser.add_argument('--chapter2-save', type=Path, required=True,
                        help='the original chapter-2 DUNE21S1.SAV (floppy)')
    parser.add_argument('--held-fort-save', type=Path, required=True,
                        help='the retained original DUNE21S1.SAV made in the held fortress')
    parser.add_argument('--amiga-save', type=Path, help='the staged Amiga save (captain-amiga-direction)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    args.scripts = Path(__file__).resolve().parents[1] / 'tests/regression'
    args.engine = args.engine.resolve(strict=True)
    args.game_data = args.game_data.resolve(strict=True)
    args.chapter2_save = args.chapter2_save.resolve(strict=True)
    args.held_fort_save = args.held_fort_save.resolve(strict=True)
    if sha256(args.chapter2_save) != CHAPTER2_SAVE_SHA256:
        parser.error('the chapter-2 save does not match the retained original')
    if sha256(args.held_fort_save) != HELD_FORT_SAVE_SHA256:
        parser.error('the held-fortress save does not match the retained original')
    if args.case in ('captain-amiga-direction', 'all'):
        if not args.amiga_data or not args.amiga_save:
            parser.error('captain-amiga-direction needs --amiga-data and --amiga-save')
        args.amiga_data = args.amiga_data.resolve(strict=True)
        args.amiga_save = args.amiga_save.resolve(strict=True)
        if sha256(args.amiga_save) != AMIGA_SAVE:
            parser.error('the Amiga save does not match the staged save')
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
