#!/usr/bin/env python3
"""Check retained paired floppy MOVE TROOP evidence for contact-close state.

The caller supplies original-game artifacts and equivalent starting saves;
this script neither runs nor distributes the original program. It checks one
constructed ordinary-troop movement, not general condition or movement parity.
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
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--native-seed', type=Path, required=True)
    parser.add_argument('--engine-seed', type=Path, required=True)
    parser.add_argument('--native-host', type=Path, required=True)
    parser.add_argument('--native-prelude', type=Path, required=True)
    parser.add_argument('--engine-binary', type=Path, required=True)
    args = parser.parse_args()
    n, e = args.native, args.engine
    nr = json.loads((n / 'result.json').read_text())
    er = json.loads((e / 'result.json').read_text())
    require(nr['exit'] == er['exit'] == 0, 'a replay did not exit successfully')
    require(nr['script'] == er['script'] == sha(n / 'input.script') == sha(e / 'input.script'),
            'the replay inputs differ')
    require(nr['seed'] == sha(args.native_seed) and er['seed'] == sha(args.engine_seed),
            'the replay seed hashes do not match')
    require(nr['nativeHost'] == sha(args.native_host) and nr['nativePrelude'] == sha(args.native_prelude),
            'the recorded original host or prelude hash does not match')
    require(er['engineBinary'] == sha(args.engine_binary), 'the recorded engine binary hash does not match')
    require(sha(n / 'drive/DUNEPRG.EXE') ==
            '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7',
            'the original program is not the observed floppy edition')
    native_seed, engine_seed = unpack(args.native_seed.read_bytes()), unpack(args.engine_seed.read_bytes())
    require(len(native_seed) == len(engine_seed) == 22051, 'unexpected seed length')
    base = len(native_seed) - 4718
    seed_diff = [i for i, (a, b) in enumerate(zip(native_seed, engine_seed)) if a != b]
    require(all(i in (base, base + 1) for i in seed_diff), 'seeds differ outside the RNG word')
    ns, es = n / 'drive/DUNE21S1.SAV', e / 'saves/DUNE21S1.SAV'
    require(nr['saved'] == sha(ns) and er['saved'] == sha(es), 'saved-file hashes do not match')
    require(nr['saved'] != nr['seed'] and er['saved'] != er['seed'], 'a replay did not write a fresh save')
    original, actual = unpack(ns.read_bytes()), unpack(es.read_bytes())
    require(len(original) == len(actual) == 22051, 'unexpected final save length')
    log = (n / 'frames/autoplay.log').read_text()
    engine_log = (e / 'saves/dune-ios.log').read_text()
    require(re.search(r'DSBRANCH .*id=662 dx=FFFF ip=A7E8', log) is not None,
            'the original did not select condition 662')
    require(re.search(r'DSTEXT .*si=E065 sentence=382\b', log) is not None,
            'the original did not display the expected sentence')
    require('condition 662, sentence 381, action 0' in engine_log and
            'Saves: DUNE21S1.SAV written' in engine_log,
            'the engine did not select the expected line and write the save')
    require('checkpoint saved' in log, 'the original save checkpoint is absent')
    require('Troops: troop 1 marches from place 12 to place 16' in engine_log,
            'the engine did not execute the expected move')
    require(original[base + 0x8ad] & 0x40 and actual[base + 0x8ad] & 0x40 and
            original[base + 0x8ae:base + 0x8b0] == actual[base + 0x8ae:base + 0x8b0] and
            original[base + 0x8ae:base + 0x8b0] != native_seed[base + 0x8ae:base + 0x8b0],
            'the saved troop movement or destination differs')
    ds = (n / 'frames/saved.ds.bin').read_bytes()
    # Staged occupation/flags/rate and days since contact; then troop 1's
    # contact bits, speech bits and last-contact day.
    offsets = (0x30, 0x32, 0x33, 0x40, 0x48, 0x49, *range(0x8ba, 0x8bf))
    differences = [(offset, original[base + offset], actual[base + offset]) for offset in offsets
                   if original[base + offset] != actual[base + offset]]
    require(all(ds[offset] == original[base + offset] for offset in offsets),
            'original checkpoint and saved contact fields disagree')
    if differences:
        for offset, wanted, got in differences:
            print('FAIL DS:%04x original=%02x engine=%02x' % (offset, wanted, got))
        return 1
    print('PASS: selected movement and checked staged and contact fields agree for this one constructed state')
    print('Other saved fields, timing and RNG are outside this check.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
