#!/usr/bin/env python3
"""Check a staged native-checkpoint bot-helper continuation, not a campaign."""
import argparse
import hashlib
import json
from pathlib import Path

SNAPSHOT = 'b52ccbc3ed725803fa7cedeac9c2bf1f98d64b3963f4b670d2e497502cb27f5f'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--probe-run', type=Path, required=True)
    ap.add_argument('--snapshot', type=Path, required=True)
    a = ap.parse_args()
    run = a.probe_run.resolve(strict=True)
    meta = json.loads((run / 'provenance.json').read_text())
    if sha(a.snapshot) != SNAPSHOT or meta.get('native_snapshot_sha256') != SNAPSHOT:
        ap.error('native injected checkpoint does not match the retained reference')
    if sha(run / 'scummvm') != meta.get('instrumented_probe_sha256'):
        ap.error('instrumented executable differs from the recorded build')
    expected = ('start room=8 stock=54 agreed=54 party=136',
                'walkway room=12 stock=54 agreed=54 party=136',
                'return room=8 stock=0 agreed=0 party=128')
    if tuple((run / 'result.txt').read_text().splitlines()) != expected:
        raise SystemExit('FAIL staged bot helper: room, stock, agreement or party differs')
    log = (run / 'saves/dune-ios.log').read_text()
    if log.count('Shipments: shipped ') != 1 or 'Shipments: shipped 540 kg' not in log:
        raise SystemExit('FAIL staged bot helper: expected one 540 kg shipment')
    print('PASS staged bot helpers: left COMM, returned and shipped 540 kg once')


if __name__ == '__main__':
    main()
