#!/usr/bin/env python3
"""Check illness deadline survives a paired recorded floppy shipment run."""
import argparse
import hashlib
import json
from pathlib import Path
from dune_save_patch import unpack

INPUT = 'd22c8797a7432cc65382e40b3e95d24db3de7cb898b2432c607c1081cbd817e9'
SEED = '93fde865987e7d90fc6701d3cba6c716f7747970609830ce0c38e4eab32b86ef'
NATIVE_OUTPUT = '7cf53eaebc92bc8c00c80fc2327f7175949903c21d2524c89fc0570baf39a1c5'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state(path):
    ds = unpack(path.read_bytes())[-4718:]
    return {key: int.from_bytes(ds[pos:pos + 2], 'little') for key, pos in
            (('deadline', 0x1156), ('stock', 0xa0), ('agreed', 0xc0), ('spent', 0x1170))}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--seed', type=Path, required=True)
    ap.add_argument('--native-run', type=Path, required=True)
    ap.add_argument('--engine-run', type=Path, required=True)
    a = ap.parse_args()
    native, engine = a.native_run.resolve(strict=True), a.engine_run.resolve(strict=True)
    nsave, esave = native / 'drive/DUNE21S1.SAV', engine / 'saves/DUNE21S1.SAV'
    meta = json.loads((engine / 'prelaunch.json').read_text())
    if sha(a.seed) != SEED or sha(nsave) != NATIVE_OUTPUT or sha(native / 'input.script') != INPUT:
        ap.error('retained native input or output does not match the recorded run')
    if sha(engine / 'input.script') != INPUT or meta.get('input_sha256') != INPUT or meta.get('seed_sha256') != SEED:
        ap.error('engine run does not record the same input and seed')
    s, n, e = state(a.seed), state(nsave), state(esave)
    log = (engine / 'saves/dune-ios.log').read_text()
    if log.count('Shipments: shipped ') != 1 or 'Shipments: shipped 540 kg' not in log:
        raise SystemExit('FAIL deadline pair: expected exactly one 540 kg engine shipment')
    if s['deadline'] != 0xffff or n != {'deadline': 0xffff, 'stock': 0, 'agreed': 54, 'spent': 54}:
        raise SystemExit(f'FAIL deadline pair: unexpected original evidence: seed={s}, final={n}')
    if e != n:
        raise SystemExit(f'FAIL deadline pair: original={n}, engine={e}')
    print('PASS deadline pair: 540 kg shipped once and selected native fields, including illness deadline, match')


if __name__ == '__main__':
    main()
