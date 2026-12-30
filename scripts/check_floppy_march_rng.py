#!/usr/bin/env python3
"""Compare a retained original march with an engine run at the same RNG boundary.

The engine run must use the harness-only random-word setting. This verifies
one constructed floppy state, not the whole movement algorithm or campaign.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from dune_save_patch import unpack


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('native-trace', 'engine', 'native-seed', 'engine-seed',
                'native-host', 'native-prelude', 'engine-binary'):
        parser.add_argument('--' + arg, type=Path, required=True)
    parser.add_argument('--scenario', choices=('longitude', 'latitude', 'remainder'), default='longitude')
    args = parser.parse_args()
    n, e = args.native_trace, args.engine
    nr = json.loads((n / 'result.json').read_text())
    er = json.loads((e / 'result.json').read_text())
    require(nr['exit'] == er['exit'] == 0, 'a replay did not exit successfully')
    if args.scenario == 'longitude':
        np = json.loads((n / 'prelaunch.json').read_text())
        native_host, native_prelude = np['host'], np['prelude']
        native_seed_hash, native_script_hash, native_final = np['seed'], np['script'], nr['finalSave']
        require(np['exe'] == sha(n / 'drive/DUNEPRG.EXE'), 'the traced executable hash differs')
        rng, destination = '89eb', 16
    else:
        native_host, native_prelude = nr['nativeHost'], nr['nativePrelude']
        native_seed_hash, native_script_hash, native_final = nr['seed'], nr['script'], nr['saved']
        rng, destination = '68c0', 22
    require(native_host == sha(args.native_host) and native_prelude == sha(args.native_prelude),
            'the original trace host or prelude hash differs')
    require(native_seed_hash == sha(args.native_seed) and er['seed'] == sha(args.engine_seed),
            'a starting save hash differs')
    require(sha(n / 'drive/DUNEPRG.EXE') ==
            '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7',
            'the original executable is not the observed floppy edition')
    require(native_script_hash == er['script'] == sha(n / 'input.script') == sha(e / 'input.script'),
            'the replay inputs differ')
    require(er['engineBinary'] == sha(args.engine_binary), 'the engine binary hash differs')
    ns, es = n / 'drive/DUNE21S1.SAV', e / 'saves/DUNE21S1.SAV'
    require(native_final == sha(ns) and native_final != native_seed_hash and
            er['saved'] == sha(es) and er['saved'] != er['seed'],
            'a saved-file hash differs or the engine did not save')
    native_seed, engine_seed = unpack(args.native_seed.read_bytes()), unpack(args.engine_seed.read_bytes())
    original, actual = unpack(ns.read_bytes()), unpack(es.read_bytes())
    require(all(len(s) == 22051 for s in (native_seed, engine_seed, original, actual)), 'unexpected save length')
    base = len(original) - 4718
    require(all(i in (base, base + 1) for i, (a, b) in enumerate(zip(native_seed, engine_seed)) if a != b),
            'the initial saves differ outside the unsynchronized RNG word')
    nl = (n / 'frames/autoplay.log').read_text()
    el = (e / 'saves/dune-ios.log').read_text()
    start_longitude = '2C15' if args.scenario == 'remainder' else '2655'
    require(re.search(r'MARCHTRACE ip=8F36 .*rng=' + rng.upper(), nl) is not None and
            re.search(r'MOVESTEP ip=9300 si=08AA .*rng=' + rng.upper() +
                      r' lon=' + start_longitude + r' lat=000A', nl) is not None,
            'the original movement boundary is not the expected state')
    if args.scenario in ('latitude', 'remainder'):
        require('MOVETEST: forced saved random word 68C0 immediately before march' in nl,
                'the original RNG synchronization was not recorded')
    if args.scenario == 'remainder':
        require(re.search(r'MOVESTEP ip=9013 si=08AA .*dx=0032 .*rng=68C0 lon=2C15 lat=000A', nl)
                is not None, 'the original sub-cell remainder step was not recorded')
    require('Harness: troop movement random word 0x' + rng in el and
            ('Troops: troop 1 marches from place 12 to place %d' % destination) in el and
            'Saves: DUNE21S1.SAV written' in el,
            'the engine did not execute and save the aligned move')
    require('condition 662, sentence 381, action 0' in el and
            re.search(r'DSBRANCH .*id=662 dx=FFFF ip=A7E8', nl) is not None,
            'the selected movement reaction differs')
    # DS:08b0..08b3 are troop 1's longitude and latitude words.
    positions = slice(base + 0x8b0, base + 0x8b4)
    expected, got = original[positions], actual[positions]
    require((n / 'frames/different-place-answer.ds.bin').read_bytes()[0x8b0:0x8b4] == expected,
            'the original checkpoint and save coordinates differ')
    if expected != got:
        print('FAIL saved coordinates: original=%s engine=%s' % (expected.hex(), got.hex()))
        return 1
    other = [(i - base, a, b) for i, (a, b) in enumerate(zip(original, actual))
             if a != b and i not in (base, base + 1)]
    if other:
        print('FAIL other saved-body differences: %s' % other)
        return 1
    print('PASS: saved bodies agree apart from the later RNG word for this aligned move')
    print('Other conditions, starting states, editions and later RNG history are unverified.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
