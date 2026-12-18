#!/usr/bin/env python3
"""Compare a floppy walk-back result with an original DOS save.

Supply the retained original input and output saves and your own game data.
The fast-capture replay checks selected state fields, not complete save parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from check_original_floppy_shipment import shipment_state
from dune_save_patch import unpack


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(path):
    ds = unpack(path.read_bytes())[-4718:]
    word = lambda offset: int.from_bytes(ds[offset:offset + 2], 'little')
    return {**shipment_state(ds), 'period': word(2),
            'display_day': ((word(2) + 3) >> 4) % 365 + 1,
            'stock_kg': 10 * word(0xa0), 'spent_today_kg': 10 * word(0x1170),
            'offers_kg': [word(0xb4 + 2 * i) * 10 for i in range(4)],
            'days_to_shipment': ds[0xcf], 'next_event_day_raw': word(0x118b),
            'armed_word': word(0x1156), 'unpaid': ds[0x11b9],
            'message_records_hex': ds[0x1177:0x118b].hex()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--input-save', type=Path, required=True)
    parser.add_argument('--original-output-save', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed, reference = args.input_save.resolve(strict=True), args.original_output_save.resolve(strict=True)
    if sha(seed) != '3cb774752ceb8e530d520edb63ceaa4518b79cf389c5b5347521c5fc7d24e126':
        parser.error('input-save does not match the retained original reference')
    if sha(reference) != 'f40aab847d0b1eafebba8e7f7838307da8735e5c2e118272ee484eed42989ff8':
        parser.error('original-output-save does not match the retained original reference')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    shutil.copyfile(seed, out / 'saves/DUNE21S1.SAV')
    script = Path(__file__).resolve().parents[1] / 'tests/regression/floppy-walk-arrival.script'
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_intro_start=99\ndune_floppy_start=99\ndune_language=2\n'
                      'dune_no_music=1\ndune_room_scans=1\ndune_scene_scripts=1\ndune_rng_seed=1\n'
                      'savepath=' + str(out / 'saves') + '\ndune_checkpoint_dir=' + str(out / 'frames') +
                      '\ndune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (out / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surface', '--no-fullscreen',
                                 '--path=' + str(data), 'dune'], cwd=out, env=env,
                                stdout=stream, stderr=subprocess.STDOUT, timeout=90)
    log_path, output_save = out / 'saves/dune-ios.log', out / 'saves/DUNE21S2.SAV'
    log = log_path.read_text() if log_path.is_file() else ''
    if result.returncode or 'Desert: Paul walks back into place 0' not in log or not output_save.is_file():
        print(f'FAIL: engine exit {result.returncode} or arrival/save missing; artifacts: {out}', file=sys.stderr)
        return 1
    original, actual = fields(reference), fields(output_save)
    differences = {k: (value, actual[k]) for k, value in original.items() if actual[k] != value}
    if differences:
        print(f'FAIL: original/engine differences {differences}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS: {len(original)} saved fields match the original foot arrival; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
