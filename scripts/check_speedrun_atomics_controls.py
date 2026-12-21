#!/usr/bin/env python3
"""Verify staged one-iteration bot reservation fault and surplus controls."""
import argparse
import json
from pathlib import Path
from check_speedrun_atomics_reservation import SNAPSHOT, atomics, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot', type=Path, required=True)
    ap.add_argument('--cases', type=Path, required=True)
    a = ap.parse_args()
    if sha(a.snapshot) != SNAPSHOT:
        ap.error('engine checkpoint does not match the recorded stage-4 state')
    root = a.cases.resolve(strict=True)
    logs = {}
    for case in ('surplus', 'captured', 'stale', 'stalled', 'cross-place', 'shrink-arrive'):
        run = root / ('case-' + case)
        meta = json.loads((run / 'provenance.json').read_text())
        if sha(run / 'scummvm') != meta['probe_sha256']:
            raise SystemExit(f'FAIL {case}: probe differs from its manifest')
        if len((run / 'after.bin').read_bytes()) != 0x1500:
            raise SystemExit(f'FAIL {case}: missing state')
        logs[case] = (run / 'saves/dune-ios.log').read_text()
    surplus = logs['surplus']
    free, _ = atomics((root / 'case-surplus/after.bin').read_bytes(), 3)
    if free != 1 or surplus.count('takes equipment 5 at place 3') != 2 or 'takes equipment 4 at place 3' not in surplus:
        raise SystemExit('FAIL surplus: expected two unreserved atomics, one reserved, and other arms')
    for case in ('captured', 'stale', 'stalled'):
        log = logs[case]
        if ('troop 10 cannot complete its atomics reservation at place 3' not in log or
                'troop 9 (2310 men) goes to fetch the atomics lying at place 3' not in log or
                'takes equipment 5 at place 3' in log):
            raise SystemExit(f'FAIL {case}: expected release, replan and preserved reserved stock')
    cross = logs['cross-place']
    if ('troop 10 lost its atomics reservation at place 3' not in cross or
            'troop 10 (2500 men) goes to fetch the atomics lying at place 4' not in cross):
        raise SystemExit('FAIL cross-place: fetcher was not replanned to a different destination')
    shrink = logs['shrink-arrive']
    if ('troop 10 takes equipment 5 at place 3' not in shrink or
            'troop 4 takes equipment 5 at place 3' in shrink or
            'troop 15 takes equipment 5 at place 3' in shrink):
        raise SystemExit('FAIL shrink-arrive: the largest eligible reserved troop did not get the remaining atomic')
    print('PASS staged surplus, capture, stale destination, stalled movement, cross-place and same-period stock shrink')


if __name__ == '__main__':
    main()
