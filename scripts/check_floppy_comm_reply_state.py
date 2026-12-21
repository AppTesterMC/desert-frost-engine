#!/usr/bin/env python3
"""Compare selected saved fields after the original 1.5x COMM reply.

Supply the original post-shipment input and the fresh original post-read save.
This compares selected fields, not complete save or campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from dune_save_patch import unpack

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(path):
    body = unpack(path.read_bytes())
    ds = body[-4718:]
    word = lambda i: int.from_bytes(ds[i:i + 2], 'little')
    record = 0x317f + 0xa2 + 3100
    return {'period': word(2), 'position': ds[4:8].hex(), 'room_action': ds[0x23],
            'phase': ds[0x2a], 'stock': word(0xa0), 'unread': ds[0xc9],
            'message_records': ds[0x1177:0x118b].hex(),
            'dialogue_record_427': body[record:record + 4].hex()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--input-save', type=Path, required=True)
    parser.add_argument('--original-output-save', type=Path, required=True)
    parser.add_argument('--out-root', type=Path, required=True)
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed, reference = args.input_save.resolve(strict=True), args.original_output_save.resolve(strict=True)
    if sha(seed) != '7b8aaeccd8a6412543f5bf56ec107172532dbed9af4a7518147ecda35f84ed42':
        parser.error('input-save does not match the retained original control')
    if sha(reference) != '83e629b4c3cc840ec3be5064bc9bd0ae9cb140915f15352cb483ae28f1dbb619':
        parser.error('original-output-save does not match the fresh original control')
    args.out_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='comm-reply-state-', dir=args.out_root)).resolve()
    (run / 'saves').mkdir()
    (run / 'frames').mkdir()
    shutil.copyfile(seed, run / 'saves/DUNE21S1.SAV')
    script = ROOT / 'tests/regression/floppy-comm-half-save.script'
    config = run / 'game.ini'
    config.write_text('[scummvm]\ndune_intro_start=99\ndune_floppy_start=99\ndune_language=1\n'
                      'dune_no_music=1\ndune_room_scans=1\ndune_scene_scripts=1\ndune_rng_seed=1\n'
                      'dune_real_time=true\ndune_test_comm_scan_rng=60389\nsavepath=' + str(run / 'saves') +
                      '\ndune_checkpoint_dir=' + str(run / 'frames') + '\ndune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (run / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surface', '--no-fullscreen',
                                 '--path=' + str(data), 'dune'], cwd=run, env=env,
                                stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    log_path, output = run / 'saves/dune-ios.log', run / 'saves/DUNE21S2.SAV'
    log = log_path.read_text() if log_path.is_file() else ''
    if result.returncode or 'condition 427,' not in log or 'Harness: COMM scan random word 0xebe5' not in log or 'Saves: DUNE21S2.SAV written' not in log or not output.is_file():
        raise SystemExit(f'FAIL COMM reply state: reply or menu save missing; evidence: {run}')
    original, actual = fields(reference), fields(output)
    differences = {key: (value, actual[key]) for key, value in original.items() if actual[key] != value}
    if differences:
        raise SystemExit(f'FAIL COMM reply state: selected original/engine differences {differences}; evidence: {run}')
    print(f'PASS COMM reply state: {len(original)} selected fields match the fresh original save; evidence: {run}')


if __name__ == '__main__':
    main()
