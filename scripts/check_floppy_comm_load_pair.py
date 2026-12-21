#!/usr/bin/env python3
"""Check one retained staged COMM-load pair and its real menu saves.

This verifies selected fields for one constructed saved state, not every
load path or full-state parity. Original data and captures are local only.
"""
import argparse
import hashlib
import json
from pathlib import Path
from dune_save_patch import unpack

SEED = '54e39c64826615f34223e9eac878924ec8bc594a5ff1482301e834a62d86211b'
INPUT = '3f199434bebc8eadf04291591c5773a2850527a842dd436a94472ad8d5447dc3'
ORIGINAL = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
OLD_SLOT2 = 'bb1c4e91d82536a55be53fefcdb4d56893c93e0b3bae36eedb7e4f43f16e2d09'
RETAINED = {
    'scummvm': 'a03e1e2615e2e2a319367f6049ee8ae7480cfcb8e7b652a89cf3e65996f25697',
    'drive/DUNE21S2.SAV': 'fc2ff582b6ea359810ffdaa2e436fbee21ac8ebf647c78475ef5fa6fadbb339a',
    'engine-saves/DUNE21S2.SAV': 'a753f8b2603011f7274a7438630d4bb9274be9b452c9daaf0f3a4308782973d3',
    'native-frames/autoplay.log': 'c273d26a4e28cd276c4a4ebc916412a5d7d83d695bf551c87f6ab5aeb444c6a2',
    'native-frames/after-wait.ds.bin': '5d1659b0a1e90b77114e8d455df88c324f6c1db890938fdba6d36bba54b623d9',
    'engine-saves/dune-ios.log': 'a01e3b09ecf0aa2c3dbfc573f9a2f61b751808ce0fbd8c8be467e8fa30d69988',
}
EXPECTED = {'room': 8, 'stock': 54, 'agreed': 54, 'spent': 0,
            'illness_day': 65535, 'game_time': 103}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(data):
    if len(data) < 4718:
        raise ValueError('truncated floppy data segment')
    word = lambda offset: int.from_bytes(data[offset:offset + 2], 'little')
    return {'room': data[0xb], 'stock': word(0xa0), 'agreed': word(0xc0),
            'spent': word(0x1170), 'illness_day': word(0x1156), 'game_time': word(2)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--previous-slot2', type=Path, required=True,
                   help='original source drive slot 2 before this run')
    a = p.parse_args()
    run = a.run.resolve(strict=True)
    meta = json.loads((run / 'prelaunch.json').read_text())
    native_seed, engine_seed = run / 'drive/DUNE21S1.SAV', run / 'engine-saves/DUNE21S1.SAV'
    native_out, engine_out = run / 'drive/DUNE21S2.SAV', run / 'engine-saves/DUNE21S2.SAV'
    for path, digest in RETAINED.items():
        if sha(run / path) != digest:
            raise SystemExit(f'FAIL COMM load pair: retained artifact changed: {path}')
    if (sha(native_seed) != SEED or sha(engine_seed) != SEED or sha(run / 'input.script') != INPUT or
            sha(run / 'drive/DUNEPRG.EXE') != ORIGINAL or sha(run / 'scummvm') != meta.get('engine_sha256') or
            meta.get('constructed_seed_sha256') != SEED or meta.get('input_sha256') != INPUT or
            meta.get('original_exe_sha256') != ORIGINAL or sha(a.previous_slot2) != OLD_SLOT2):
        raise SystemExit('FAIL COMM load pair: input or executable provenance mismatch')
    if sha(native_out) == OLD_SLOT2:
        raise SystemExit('FAIL COMM load pair: native slot 2 did not change')
    native_log = (run / 'native-frames/autoplay.log').read_text()
    engine_log = (run / 'engine-saves/dune-ios.log').read_text()
    for label, log in (('native', native_log), ('engine', engine_log)):
        if 'checkpoint loaded-comm' not in log or 'checkpoint after-wait' not in log or 'checkpoint saved-slot2' not in log:
            raise SystemExit(f'FAIL COMM load pair: {label} checkpoints missing')
    if 'SHIPTRACE' not in native_log or 'ip=2878' in native_log or 'Shipments: shipped ' in engine_log:
        raise SystemExit('FAIL COMM load pair: missing native trace or unexpected shipment')
    if 'Saves: DUNE21S2.SAV written' not in engine_log:
        raise SystemExit('FAIL COMM load pair: engine menu save missing')
    snapshots = {'native input': unpack(native_seed.read_bytes())[-4718:],
                 'native after wait': (run / 'native-frames/after-wait.ds.bin').read_bytes(),
                 'native slot 2': unpack(native_out.read_bytes())[-4718:],
                 'engine slot 2': unpack(engine_out.read_bytes())[-4718:]}
    for label, data in snapshots.items():
        if fields(data) != EXPECTED:
            raise SystemExit(f'FAIL COMM load pair: {label}: {fields(data)}')
    native, engine = snapshots['native slot 2'], snapshots['engine slot 2']
    differences = sum(x != y for x, y in zip(native, engine))
    print(f'PASS staged COMM load: no shipment and six selected fields match; '
          f'{differences} full saved-block bytes differ')
    print('Limits: original seed is constructed from a native checkpoint; input timing and runtime RNG '
          'are unmatched. Native output freshness is inferred from a changed slot and completed script, '
          'not a DOS file-write trace.')


if __name__ == '__main__':
    main()
