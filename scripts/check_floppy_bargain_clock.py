#!/usr/bin/env python3
"""Compare a retained native/engine Duncan offer-menu idle clock observation."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from PIL import Image
from dune_clock_provenance import verify_observer

SEED_SHA = '93fde865987e7d90fc6701d3cba6c716f7747970609830ce0c38e4eab32b86ef'
SCRIPT_SHA = 'dd7da5276cf39f5f80dc1c93ebdd1a437e2d5bb631fd27c0811d853aeaeea759'
NATIVE_EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_OFFER_CROP = 'feba2739d388066f3aea6ff4813c573153e6f30c5e50b2a482b5adc7f06a749c'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crop(path):
    with Image.open(path) as image:
        return hashlib.sha256(image.convert('RGB').crop((100, 25, 280, 95)).tobytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--engine-probe', type=Path, required=True,
                    help='retained private observer binary used by the run')
    ap.add_argument('--allow-missing-result', action='store_true',
                    help='permit a historical baseline without a saved process result')
    a = ap.parse_args()
    run = a.run.resolve(strict=True)
    probe = a.engine_probe.resolve(strict=True)
    meta = json.loads((run / 'prelaunch.json').read_text())
    try:
        verify_observer(probe, meta['engine_probe_sha256'])
    except ValueError as exc:
        ap.error(str(exc))
    result_path = run / 'result.json'
    if not result_path.exists() and not a.allow_missing_result:
        ap.error('run has no recorded process result; use --allow-missing-result only for historical evidence')
    if result_path.exists():
        result = json.loads(result_path.read_text())
        if result.get('exit_code') != 0 or result.get('binary_sha256_after') != sha(probe):
            ap.error('candidate run did not finish successfully with the retained observer')
    if (meta['seed_sha256'] != SEED_SHA or meta['script_sha256'] != SCRIPT_SHA or
            sha(run / 'input.script') != SCRIPT_SHA or
            sha(run / 'native/drive/DUNE21S1.SAV') != SEED_SHA or
            sha(run / 'engine/saves/DUNE21S1.SAV') != SEED_SHA or meta['native_exe_sha256'] != NATIVE_EXE_SHA or
            sha(run / 'native/drive/DUNEPRG.EXE') != NATIVE_EXE_SHA):
        ap.error('run does not match the retained seed, script and native executable')
    names = ('c22-02-d6', 'bargain-idle-16s')
    native = [(run / 'native/frames' / (name + '.ds.bin')).read_bytes() for name in names]
    timing = [json.loads((run / 'native/frames' / (name + '.json')).read_text()) for name in names]
    if any(len(ds) != 65536 for ds in native) or timing[1]['emulated_ms'] - timing[0]['emulated_ms'] != 16000:
        raise SystemExit('FAIL native checkpoints: missing state or different emulated interval')
    if any(crop(run / 'native/frames' / (name + '.png')) != NATIVE_OFFER_CROP for name in names):
        raise SystemExit('FAIL native checkpoints: observed offer crop changed')
    if len({crop(run / 'engine/frames' / (name + '.png')) for name in names}) != 1:
        raise SystemExit('FAIL engine checkpoints: offer crop changed during idle')
    native_clock = [int.from_bytes(ds[2:4], 'little') for ds in native]
    if native_clock != [103, 104] or any(ds[0x2c74] != 0 for ds in native):
        raise SystemExit(f'FAIL native checkpoints: clock={native_clock}, suspend flag changed')
    log = (run / 'engine/saves/dune-ios.log').read_text()
    if 'Dialogue: entry 1324, condition 179, sentence 228, action 4' not in log:
        raise SystemExit('FAIL engine checkpoint: expected Duncan offer not selected')
    records = {}
    for name, clock, mode in re.findall(r'CLOCKPROBE (\S+) clock=(\d+) mode=(\d+)', log):
        if name in names:
            if name in records:
                raise SystemExit('FAIL engine checkpoint: duplicate clock record')
            records[name] = (int(clock), int(mode))
    if set(records) != set(names) or any(records[name][1] != 2 for name in names):
        raise SystemExit(f'FAIL engine checkpoint: missing clock or not in offer talk: {records}')
    engine_clock = [records[name][0] for name in names]
    if engine_clock != native_clock:
        raise SystemExit(f'FAIL Duncan offer clock: native={native_clock}, engine={engine_clock}')
    print(f'PASS floppy Duncan offer clock: native={native_clock}, engine={engine_clock}')


if __name__ == '__main__':
    main()
