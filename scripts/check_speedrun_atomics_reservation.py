#!/usr/bin/env python3
"""Check the first actual bot allocation iteration from an engine snapshot.

This checkpoint is an assisted bot capture. The probe restores saved DS only;
its unsaved RNG is not reconstructed and it is not original-game evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

SNAPSHOT = '1b0fda0faf29f97046d11ea40d84afe9e52bf9cbc08282aedfadd3a77f7e8e85'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomics(data, place):
    base = 0x100 + place * 28
    stock, troop = data[base + 25], data[base + 9]
    seen, equipped = set(), set()
    while 1 <= troop <= 68 and troop not in seen:
        seen.add(troop)
        offset = 0x8aa + (troop - 1) * 27
        if data[offset + 25] & 4:
            equipped.add(troop)
        troop = data[offset + 1]
    if troop:
        raise ValueError('invalid troop chain in probe state')
    return max(0, stock - len(equipped)), equipped


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot', type=Path, required=True)
    ap.add_argument('--probe-run', type=Path, required=True)
    a = ap.parse_args()
    run = a.probe_run.resolve(strict=True)
    if sha(a.snapshot) != SNAPSHOT:
        ap.error('engine snapshot does not match the recorded stage-4 checkpoint')
    manifest = json.loads((run / 'provenance.json').read_text())
    if sha(run / 'scummvm') != manifest['probe_sha256']:
        ap.error('probe binary does not match its provenance')
    before, after = a.snapshot.read_bytes(), (run / 'after.bin').read_bytes()
    if len(before) != 0x1500 or len(after) != 0x1500:
        raise SystemExit('FAIL atomic reservation: missing or truncated state')
    free_before, owners_before = atomics(before, 3)
    free_after, owners_after = atomics(after, 3)
    if free_before != 3:
        raise SystemExit(f'FAIL atomic reservation: expected 3 free atomics at start, got {free_before}')
    log = (run / 'saves/dune-ios.log').read_text()
    assigned = {int(i) for i in re.findall(r'troop (\d+) \(\d+ men\) goes to fetch the atomics lying at place 3', log)}
    if len(assigned) != 3:
        raise SystemExit(f'FAIL atomic reservation: expected three fetchers, got {sorted(assigned)}')
    taken = owners_after - owners_before
    unreserved = taken - assigned
    if unreserved:
        raise SystemExit(f'FAIL atomic reservation: unreserved troops {sorted(unreserved)} took reserved stock; '
                         f'fetchers={sorted(assigned)}, free {free_before}->{free_after}')
    stock_offset = 0x100 + 3 * 28 + 25
    if (before[stock_offset] != after[stock_offset] or not owners_before <= owners_after or
            free_after != free_before - len(taken)):
        raise SystemExit('FAIL atomic reservation: stock or existing holders changed without a '
                         f'corresponding reserved acquisition; free {free_before}->{free_after}, '
                         f'new holders={sorted(taken)}')
    print(f'PASS atomic reservation: fetchers={sorted(assigned)}, free {free_before}->{free_after}, '
          f'new holders={sorted(taken)}')


if __name__ == '__main__':
    main()
