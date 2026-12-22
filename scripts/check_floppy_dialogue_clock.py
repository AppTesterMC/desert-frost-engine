#!/usr/bin/env python3
"""Compare a retained native/engine Duncan dialogue idle-clock observation.

This checks one floppy dialogue scenario, not other dialogue kinds or editions.
It requires local game-derived native frames, engine frames and checkpoint log.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from PIL import Image
from dune_clock_provenance import verify_observer

SEED_SHA = '93fde865987e7d90fc6701d3cba6c716f7747970609830ce0c38e4eab32b86ef'
SCRIPT_SHA = '93d0a4b8bde4f8635b2d84a91a715977c0b0bccc79d068898777eb0b8bfff068'
NATIVE_EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_DIALOGUE_CROP = '06a6bada472f5bf6c18b764a58d3780c0fbe63c84d9c2ad2def8e5958ab289dd'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crop_hash(path):
    with Image.open(path) as image:
        return hashlib.sha256(image.convert('RGB').crop((100, 38, 280, 80)).tobytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--engine-probe', type=Path, required=True,
                    help='retained private observer binary used by the run')
    ap.add_argument('--allow-missing-result', action='store_true',
                    help='permit a historical baseline without a saved process result')
    ap.add_argument('--require-engine-state', action='store_true',
                    help='also compare the selected persistent state at both checkpoints')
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
    if (meta['seed_sha256'] != SEED_SHA or meta['input_sha256'] != SCRIPT_SHA or
            sha(run / 'input.script') != SCRIPT_SHA or
            sha(run / 'native/drive/DUNE21S1.SAV') != SEED_SHA or
            sha(run / 'engine/saves/DUNE21S1.SAV') != SEED_SHA or
            meta['native_exe_sha256'] != NATIVE_EXE_SHA or
            sha(run / 'native/drive/DUNEPRG.EXE') != NATIVE_EXE_SHA):
        ap.error('run does not match the retained seed, script and native executable')
    names = ('c22-02-d1', 'duncan-idle-65s')
    native = [(run / 'native/frames' / (name + '.ds.bin')).read_bytes() for name in names]
    timing = [json.loads((run / 'native/frames' / (name + '.json')).read_text()) for name in names]
    if any(len(ds) != 65536 for ds in native) or timing[1]['emulated_ms'] - timing[0]['emulated_ms'] != 65000:
        raise SystemExit('FAIL native checkpoints: missing state or different emulated interval')
    if any(crop_hash(run / 'native/frames' / (name + '.png')) != NATIVE_DIALOGUE_CROP for name in names):
        raise SystemExit('FAIL native checkpoints: observed dialogue crop changed')
    engine_crops = [crop_hash(run / 'engine/frames' / (name + '.png')) for name in names]
    if engine_crops[0] != engine_crops[1]:
        raise SystemExit('FAIL engine checkpoints: dialogue crop changed during idle')
    native_clock = [int.from_bytes(ds[2:4], 'little') for ds in native]
    native_count = [int.from_bytes(ds[0x4237:0x4239], 'little') for ds in native]
    if native_clock != [103, 104] or any(ds[0x2c74] != 0 for ds in native):
        raise SystemExit(f'FAIL native checkpoints: clock={native_clock}, suspend flag changed')
    log = (run / 'engine/saves/dune-ios.log').read_text()
    if 'Dialogue: entry 1288, condition 170, sentence 220, action 0' not in log:
        raise SystemExit('FAIL engine checkpoint: expected Duncan dialogue was not selected')
    records = {}
    for name, clock, mode in re.findall(r'CLOCKPROBE (\S+) clock=(\d+) mode=(\d+)', log):
        if name in names:
            if name in records:
                raise SystemExit('FAIL engine checkpoint: duplicate clock record')
            records[name] = (int(clock), int(mode))
    if set(records) != set(names) or any(records[name][1] != 2 for name in names):
        raise SystemExit(f'FAIL engine checkpoint: missing clock or not in normal talk: {records}')
    engine_clock = [records[name][0] for name in names]
    if engine_clock != native_clock:
        raise SystemExit(f'FAIL dialogue clock: native={native_clock}, engine={engine_clock}; '
                         f'native countdown={native_count}')
    if a.require_engine_state:
        frames = run / 'engine/frames'
        observed = [(frames / (name + '.clock.ds.bin')).read_bytes() for name in names]
        if any(len(ds) != 4718 for ds in observed):
            raise SystemExit('FAIL engine checkpoint: missing state snapshots')
        fields = (0x02, 0x03, 0x1172, 0x1173, 0x263, 0x27f, 0x2b7)
        mismatches = [(name, hex(i), original[i], engine[i])
                      for name, original, engine in zip(names, native, observed)
                      for i in fields if original[i] != engine[i]]
        if mismatches:
            raise SystemExit(f'FAIL selected persistent state: {mismatches}')
    print(f'PASS floppy Duncan dialogue clock: native={native_clock}, engine={engine_clock}' +
          (', selected persistent fields match' if a.require_engine_state else ''))


if __name__ == '__main__':
    main()
