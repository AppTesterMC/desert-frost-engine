#!/usr/bin/env python3
"""Compare two transient fields after a staged floppy load and map exit.

This focused check uses a retained original execution and a candidate engine
execution of the same script and constructed seed. It does not establish full
save-state parity, natural-campaign reachability, or timing equivalence.
"""
import argparse
import hashlib
import json
from pathlib import Path

from dune_save_patch import unpack


SEED_SHA = '54e39c64826615f34223e9eac878924ec8bc594a5ff1482301e834a62d86211b'
SCRIPT_SHA = '3f199434bebc8eadf04291591c5773a2850527a842dd436a94472ad8d5447dc3'
NATIVE_EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_LOADED_SHA = '4ddf9b0cb5c23bf358bdd42272f22643dbf1feef4799839f6d6ed122812330d2'
NATIVE_RETURN_SHA = '5d1659b0a1e90b77114e8d455df88c324f6c1db890938fdba6d36bba54b623d9'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def transient(data):
    return (int.from_bytes(data[0x14:0x16], 'little'), data[0x1a])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-run', type=Path, required=True)
    parser.add_argument('--candidate-run', type=Path, required=True)
    args = parser.parse_args()
    reference = args.reference_run.resolve(strict=True)
    candidate = args.candidate_run.resolve(strict=True)
    native_loaded = reference / 'native-frames/loaded.ds.bin'
    native_returned = reference / 'native-frames/after-wait.ds.bin'
    metadata = json.loads((candidate / 'prelaunch.json').read_text())
    for path, digest in ((native_loaded, NATIVE_LOADED_SHA),
                         (native_returned, NATIVE_RETURN_SHA),
                         (reference / 'drive/DUNEPRG.EXE', NATIVE_EXE_SHA),
                         (candidate / 'input.script', SCRIPT_SHA),
                         (candidate / 'engine-saves/DUNE21S1.SAV', SEED_SHA),
                         (candidate / 'scummvm', metadata['engine_sha256'])):
        if sha(path) != digest:
            raise SystemExit(f'FAIL provenance: {path.name} differs from retained input')
    if transient(native_loaded.read_bytes()) != (8, 1):
        raise SystemExit('FAIL native loaded checkpoint: expected constructed state missing')
    expected = transient(native_returned.read_bytes())
    if expected != (0, 0):
        raise SystemExit(f'FAIL native return checkpoint: unexpected fields {expected}')
    log = (candidate / 'engine-saves/dune-ios.log').read_text()
    if any(s not in log for s in ('Saves: slot 0 loaded', 'checkpoint loaded-comm', 'checkpoint after-wait',
                                  'Map command: EXIT MAPS', 'checkpoint saved-slot2',
                                  'Saves: DUNE21S2.SAV written')):
        raise SystemExit('FAIL candidate: missing scripted checkpoints or menu save')
    if 'Shipments: shipped ' in log:
        raise SystemExit('FAIL candidate: unexpected shipment on the room redraw')
    actual = transient(unpack((candidate / 'engine-saves/DUNE21S2.SAV').read_bytes())[-4718:])
    if actual != expected:
        raise SystemExit(f'FAIL floppy COMM return: native speaker/argument={expected}, engine={actual}')
    print(f'PASS floppy COMM return: native and engine speaker/argument={actual}')
    print('Limits: one constructed saved state, scripted input and engine menu save; native state comes from '
          'a retained checkpoint. Full state, runtime RNG and exact input timing remain unmatched.')


if __name__ == '__main__':
    main()
