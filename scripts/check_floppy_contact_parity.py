#!/usr/bin/env python3
"""Compare a retained original floppy contact with an engine continuation.

This checks two observed contact records and the complete saved body except
the unsynchronized RNG word. It does not prove all outcomes of a condition.
All game files and logs remain local and are supplied by the caller.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from dune_save_patch import unpack


SELECTIONS = {
    'mining': ((3528, 'DDB1', 492, 223), (3636, 'DE1D', 519, 249)),
    'prospector': ((3528, 'DDB1', 492, 223), (3648, 'DE29', 522, 252)),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_successful_engine_save(engine, engine_save, seed_hash):
    comparison = engine / 'comparison.json'
    result = json.loads(comparison.read_text()) if comparison.exists() else json.loads((engine / 'result.json').read_text())
    if (type(result.get('exit_code')) is not int or result['exit_code'] != 0 or
            (comparison.exists() and result.get('passed') is not True) or
            result['saved'] != sha(engine_save) or result['saved'] == seed_hash):
        raise ValueError('the engine run did not record a successful fresh save')


def compare(native, engine, native_seed, engine_seed, native_host, prelude, binary, case):
    np = json.loads((native / 'prelaunch.json').read_text())
    nr = json.loads((native / 'result.json').read_text())
    ep = json.loads((engine / 'prelaunch.json').read_text())
    native_save = native / 'drive/DUNE21S1.SAV'
    engine_save = engine / 'saves/DUNE21S1.SAV'
    if not (np['seed'] == sha(native_seed) and ep['seed'] == sha(engine_seed)):
        raise ValueError('seed hashes do not match the recorded launches')
    if not (np['script'] == ep['script'] == sha(native / 'input.script') == sha(engine / 'input.script')):
        raise ValueError('input scripts or their recorded hashes differ')
    if not (np['host'] == sha(native_host) and np['prelude'] == sha(prelude) and
            np['exe'] == sha(native / 'drive/DUNEPRG.EXE') and ep['engine'] == sha(binary) and
            ep['config'] == sha(engine / 'config-before.ini')):
        raise ValueError('recorded executable, host, prelude or configuration hash differs')
    if (type(nr.get('exit_code')) is not int or nr['exit_code'] != 0 or
            nr['saved'] != sha(native_save) or nr['saved'] == np['seed']):
        raise ValueError('the original run did not record a fresh save')
    require_successful_engine_save(engine, engine_save, ep['seed'])

    initial_original, initial_engine = unpack(native_seed.read_bytes()), unpack(engine_seed.read_bytes())
    original, actual = unpack(native_save.read_bytes()), unpack(engine_save.read_bytes())
    if any(len(x) != 22051 for x in (initial_original, initial_engine, original, actual)):
        raise ValueError('unexpected floppy saved-body length')
    state_base = len(original) - 4718
    initial_diffs = [i for i, (a, b) in enumerate(zip(initial_original, initial_engine)) if a != b]
    if any(i not in (state_base, state_base + 1) for i in initial_diffs):
        raise ValueError('input saves differ beyond the unsynchronized RNG word')

    nl = (native / 'frames/autoplay.log').read_text().split('checkpoint restored-map', 1)[1]
    el = (engine / 'saves/dune-ios.log').read_text().split('checkpoint restored-map', 1)[1]
    if 'checkpoint saved' not in nl or 'Saves: DUNE21S1.SAV written' not in el:
        raise ValueError('contact continuation did not reach both saved checkpoints')
    for offset, si, condition, sentence in SELECTIONS[case]:
        if not (re.search(r'DSEVAL .*si=' + si + r' id=' + str(condition) + r' sentence=' + str(sentence) + r'\b', nl) and
                re.search(r'DSBRANCH .*si=' + si + r' id=' + str(condition) + r' dx=FFFF ip=A7E8\b', nl) and
                re.search(r'DSTEXT .*si=' + si + r' sentence=' + str(sentence) + r'\b', nl) and
                f'entry {offset}, condition {condition}, sentence {sentence - 1}, action 0' in el):
            raise ValueError(f'condition {condition} selection or action differs')
    differences = [{'offset': hex(i - state_base) if i >= state_base else 'body:' + hex(i),
                    'original': a, 'engine': b}
                   for i, (a, b) in enumerate(zip(original, actual)) if a != b]
    nonrandom = [d for d in differences if d['offset'] not in ('0x0', '0x1')]
    return {'case': case, 'conditions': [x[2] for x in SELECTIONS[case]],
            'nativeSaveSha256': sha(native_save), 'engineSaveSha256': sha(engine_save),
            'engineBinarySha256': sha(binary), 'nonRandomDifferences': nonrandom,
            'scope': 'one matched-input floppy contact; timing/RNG unsynchronized; native file write not traced'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('native-run', 'engine-run', 'native-seed', 'engine-seed', 'native-host', 'native-prelude', 'engine-binary'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--case', choices=SELECTIONS, required=True)
    args = parser.parse_args()
    try:
        result = compare(args.native_run, args.engine_run, args.native_seed, args.engine_seed,
                         args.native_host, args.native_prelude, args.engine_binary, args.case)
    except (OSError, KeyError, ValueError, IndexError) as error:
        parser.exit(2, f'invalid or incomplete contact evidence: {error}\n')
    print(json.dumps(result, indent=2))
    return 1 if result['nonRandomDifferences'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
