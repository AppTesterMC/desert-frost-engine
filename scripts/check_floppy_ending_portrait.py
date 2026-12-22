#!/usr/bin/env python3
"""Compare one staged floppy Emperor portrait; not a full ending fidelity test."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image

SEED = 'a9ab13c7dcab8e97de9e461cbe8e62917bd34c8eef4565ac7f4498559da47d76'
EXE = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_PNG = 'df19e425afaba961e3a9a2a3a5639cfd0d670d19573d0bda6d3088cc32db2858'
NATIVE_SCRIPT = '0b4fe30fc3e7db782462e5dcbc3307e84d6b4b741bef57603a6132144fbafc87'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('run', 'native', 'binary'):
        p.add_argument('--' + key, type=Path, required=True)
    a = p.parse_args()
    run, native = a.run, a.native
    pre = json.loads((run / 'prelaunch.json').read_text())
    result = json.loads((run / 'result.json').read_text())
    assert pre['binary'] == sha(a.binary) == result['binary_after'] and result.get('exit_code') == 0
    assert pre['seed'] == sha(run / 'saves/DUNE21S1.SAV') == SEED
    assert pre['script'] == sha(run / 'input.script') and pre['config'] == sha(run / 'config-before.ini')
    assert sha(native / 'drive/DUNEPRG.EXE') == EXE and sha(native / 'input.script') == NATIVE_SCRIPT
    assert sha(native / 'frames/result.png') == NATIVE_PNG
    with Image.open(native / 'frames/result.png') as im:
        expected = im.convert('RGB').crop((20, 3, 81, 64)).tobytes()
    with Image.open(run / 'frames/ending.png') as im:
        actual = im.convert('RGB').crop((20, 3, 81, 64)).tobytes()
    errors = [max(abs(expected[i + j] - actual[i + j]) for j in range(3)) for i in range(0, len(expected), 3)]
    mismatch = sum(e > 6 for e in errors)
    if mismatch:
        raise SystemExit(f'FAIL staged Emperor portrait: {mismatch}/{len(errors)} pixels differ by more than 6 RGB levels')
    print(f'PASS staged Emperor portrait: {len(errors)} pixels within 6 RGB levels; one seed/frame only')


if __name__ == '__main__':
    main()
