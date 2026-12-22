#!/usr/bin/env python3
"""Check one original floppy period with Gurney training a troop.

The present case continues a native checkpoint in a private engine probe.
Absent and desert variants are staged engine controls, not native evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path

BEFORE_SHA = '98202bf1ce1b3330c940b8d57c606dc6f3431dbab7b04e5d461cc1a135e4cab5'
AFTER_SHA = 'adc753d1cac34116ed52abab886d480e4bdf2e2a3d787921294dd89d011542ee'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--native-before', type=Path, required=True)
    ap.add_argument('--native-after', type=Path, required=True)
    ap.add_argument('--probe', type=Path, required=True)
    a = ap.parse_args()
    if sha(a.native_before) != BEFORE_SHA or sha(a.native_after) != AFTER_SHA:
        ap.error('native snapshots differ from the retained chapter-22 checkpoints')
    probe = a.probe.resolve(strict=True)
    meta = json.loads((probe / 'provenance.json').read_text())
    if sha(probe / 'scummvm') != meta['instrumented_probe_sha256']:
        ap.error('private probe differs from its manifest')
    before, native = a.native_before.read_bytes(), a.native_after.read_bytes()
    if len(before) != 65536 or len(native) != 65536:
        ap.error('native state dumps are incomplete')
    if (int.from_bytes(before[2:4], 'little'), int.from_bytes(native[2:4], 'little')) != (103, 104):
        raise SystemExit('FAIL native checkpoint: expected one game period')
    if before[0x101a:0x101c] != bytes.fromhex('80 17'):
        raise SystemExit('FAIL native checkpoint: Gurney not settled at place 22')
    offset = 0x8aa + 3 * 27
    native_troop = native[offset:offset + 27]
    for case in ('present', 'absent', 'desert'):
        staged = (probe / case / 'before.bin').read_bytes()
        expected = bytearray(before[:4718])
        if case == 'absent':
            expected[0x101a:0x101c] = bytes.fromhex('00 00')
        elif case == 'desert':
            expected[0x101a:0x101c] = bytes.fromhex('00 17')
        if staged != expected:
            raise SystemExit('FAIL ' + case + ': pre-period engine state differs from the intended input')
        state = (probe / case / 'after.bin').read_bytes()
        if len(state) != 4718 or int.from_bytes(state[2:4], 'little') != 104:
            raise SystemExit('FAIL ' + case + ': engine period state missing')
        troop = state[offset:offset + 27]
        if case == 'present' and troop != native_troop:
            changes = [(hex(i), x, y) for i, (x, y) in enumerate(zip(native_troop, troop)) if x != y]
            raise SystemExit(f'FAIL Gurney training: original vs engine troop-4 fields {changes}')
        if case != 'present' and int.from_bytes(troop[12:14], 'little') != 9:
            raise SystemExit('FAIL staged ' + case + ': incorrect no-trainer countdown')
    print('PASS floppy Gurney training: original troop 4 matches; staged no-trainer controls pass')


if __name__ == '__main__':
    main()
