#!/usr/bin/env python3
"""Check staged refusal/recovery of an atomic carrier's return order."""
import argparse
import json
from pathlib import Path
from check_speedrun_atomics_reservation import SNAPSHOT, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot', type=Path, required=True)
    ap.add_argument('--probe-run', type=Path, required=True)
    ap.add_argument('--case', choices=('return-refusal', 'return-recover', 'return-alternate', 'return-capture-recover'), required=True)
    a = ap.parse_args()
    run = a.probe_run.resolve(strict=True)
    if sha(a.snapshot) != SNAPSHOT:
        ap.error('engine checkpoint does not match the recorded stage-4 state')
    meta = json.loads((run / 'provenance.json').read_text())
    if sha(run / 'scummvm') != meta['probe_sha256']:
        ap.error('probe differs from its manifest')
    ds = (run / 'after.bin').read_bytes()
    if len(ds) != 0x1500:
        raise SystemExit('FAIL return: state missing or truncated')
    offset = 0x8aa + 9 * 27
    occ, equipment = ds[offset + 3], ds[offset + 25]
    place = (int.from_bytes(ds[offset + 4:offset + 6], 'little') - 0x100) // 28
    log = (run / 'saves/dune-ios.log').read_text()
    success = 'troop 10 has the atomics and marches back to place '
    failure = 'troop 10 cannot return with atomics; will retry'
    if not equipment & 4 or 'troop 10 takes equipment 5 at place 5' not in log:
        raise SystemExit('FAIL return: staged troop did not acquire the atomic')
    if a.case == 'return-refusal':
        if failure not in log or success in log or occ & 0x40 or place != 5:
            raise SystemExit(f'FAIL return-refusal: false success or missing retry, occ={occ:#x}, place={place}')
    elif a.case == 'return-alternate':
        if failure in log or success + '4' not in log or place != 4:
            raise SystemExit(f'FAIL return-alternate: did not choose safe place 4, occ={occ:#x}, place={place}')
    elif failure not in log or success not in log or not 2 <= place <= 4:
        raise SystemExit(f'FAIL return-recover: no successful bounded retry, occ={occ:#x}, place={place}')
    print(f'PASS staged {a.case}: occ={occ:#x}, place={place}')


if __name__ == '__main__':
    main()
