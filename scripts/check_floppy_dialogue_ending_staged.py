#!/usr/bin/env python3
"""Check one synthetic expired-shipment ending reached during dialogue.

This compares a specific non-menu click against a retained native observation;
the starting save is intentionally patched and is not natural campaign proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image

SEED_SHA = 'a9ab13c7dcab8e97de9e461cbe8e62917bd34c8eef4565ac7f4498559da47d76'
SCRIPT_SHA = '6015ef6ecbbbccefe8dbf3d244ca837f781084a911a0df1499719085500ff5fe'
NATIVE_EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_CROP = 'eae107b9148bf8f765a35546ba8845640c0d8b066c01890fb9ff8c06abd7d207'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crop(path):
    with Image.open(path) as image:
        return hashlib.sha256(image.convert('RGB').crop((0, 0, 320, 64)).tobytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run', type=Path, required=True)
    a = ap.parse_args()
    run = a.run.resolve(strict=True)
    meta = json.loads((run / 'prelaunch.json').read_text())
    if (meta['seed_sha256'] != SEED_SHA or sha(run / 'native/drive/DUNE21S1.SAV') != SEED_SHA or
            meta['script_sha256'] != SCRIPT_SHA or sha(run / 'input.script') != SCRIPT_SHA or
            meta['native_exe_sha256'] != NATIVE_EXE_SHA or sha(run / 'native/drive/DUNEPRG.EXE') != NATIVE_EXE_SHA):
        ap.error('run does not match the retained staged seed, script and native executable')
    names = ('staged-after-expiry', 'staged-after-click')
    native = [crop(run / 'native/frames' / (name + '.png')) for name in names]
    if native != [NATIVE_CROP, NATIVE_CROP]:
        raise SystemExit('FAIL native ending reference: crop changed')
    log = (run / 'engine/saves/dune-ios.log').read_text()
    required = ('the demand went unanswered for four days, the Emperor strikes',
                'the ending "As Paul Atreides failed', 'checkpoint staged-after-expiry',
                'click left 160 80', 'checkpoint staged-after-click')
    previous = -1
    for item in required:
        previous = log.find(item, previous + 1)
        if previous < 0:
            raise SystemExit('FAIL engine ending scenario: missing or out-of-order ' + item)
    engine = [crop(run / 'engine/frames' / (name + '.png')) for name in names]
    if engine[0] != engine[1]:
        raise SystemExit('FAIL staged ending: non-menu click changes the engine screen, while the native ending remains')
    print('PASS staged ending: non-menu click leaves the ending in place')


if __name__ == '__main__':
    main()
