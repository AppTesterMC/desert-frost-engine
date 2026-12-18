#!/usr/bin/env python3
"""Check the chapter-17 room greeting continuation using an original save.

The chapter-16 save and legally obtained floppy data are supplied by the user.
This focused fast-capture check does not establish full campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

import dune_save_patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--chapter16-saves', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--clear-rally-flag', action='store_true',
                        help='clear the met-Stilgar flag in a copied save for a constructed control')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    saves = args.chapter16_saves.resolve(strict=True)
    if not (saves / 'DUNE21S1.SAV').is_file():
        parser.error('chapter16-saves needs DUNE21S1.SAV from the original chapter 16')
    seed_hash = hashlib.sha256((saves / 'DUNE21S1.SAV').read_bytes()).hexdigest()
    if seed_hash != '79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030':
        parser.error('chapter 16 slot 1 does not match the retained original reference')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    for path in saves.glob('*.SAV'):
        shutil.copyfile(path, out / 'saves' / path.name)
    if args.clear_rally_flag:
        copied_save = out / 'saves' / 'DUNE21S1.SAV'
        packed = copied_save.read_bytes()
        body = dune_save_patch.unpack(packed)
        offset = len(body) - 4718 + 0x0a
        if not body[offset] & 0x10:
            parser.error('reference save does not have the expected rally flag')
        body[offset] &= ~0x10
        copied_save.write_bytes(dune_save_patch.pack(body, packed))
    script = root / 'tests/regression/floppy-recruit-continuation.script'
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (out / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                 '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
    log_path = out / 'saves' / 'dune-ios.log'
    log = log_path.read_text() if log_path.is_file() else ''
    verb = 'WORK FOR ME' if args.clear_rally_flag else 'RALLY ME'
    expected = ('Room: character 14 speaks on entry', 'condition 467',
                f'Talk command: " {verb} "', 'Troops: troop 4 rallied', 'checkpoint c17-08-rally',
                'Tap: conversation page', 'condition 465', 'checkpoint c17-09')
    position = 0
    missing = []
    for part in expected:
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    if result.returncode or missing:
        print(f'FAIL: engine exit {result.returncode}; missing or out of order {missing}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS: {verb}; Fremen greeting continues after recruitment; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
