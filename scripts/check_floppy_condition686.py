#!/usr/bin/env python3
"""Compare engine dialogue selection with three retained native floppy snapshots.

Original assets and captures must be supplied separately. This checks only
selector outcomes, not an equivalent scene, runtime RNG or persistent state.
"""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from dune_dat import unhsq

EXPECTED = {
    'drive/DUNEPRG.EXE': '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7',
    'drive/DUNE21S1.SAV': '3cb774752ceb8e530d520edb63ceaa4518b79cf389c5b5347521c5fc7d24e126',
    'host/Program.cs': 'c1cd644b2eb20eda04bb5abd9169a4dd067c7673c4e8c971097893cdbcf56bbd',
    'host/bin/Release/net10.0/DuneAutoplay.dll': '550cdc88a80ef26495cbd0b399cbc64cde07e1b446c3211ae07b4e2ad67fee89',
    'capture/autoplay.log': '33f7ebce1ecdce61b0fa1407dedfe262f70beb634447183407d2162346579326',
    'capture/condition686-01-entry.ds.bin': '985dc0ad98f7e4c6542233cd3ddf1a95324c7a70c0eb83f76b8942be816f4ebf',
    'capture/condition686-02-entry.ds.bin': '0af1901643a4203f19a1487f9dbf7d1a3f1aba737e2bff132c489461b7946998',
    'capture/condition686-03-entry.ds.bin': '7e2d108980e4eb0b47840b184a5c5f7e82595c147ece292cae7f9984f7d3c29a',
}
INPUT_HASHES = ('e1b9cc31b60ff43b509040be404284548d1085606740bb09aa7e3dc392264bde',
                '7365253fa40a597571ae10e52d7280ee3b633132c7f7d97b06df89afcd264593')
RESOURCE_HASHES = {
    'CONDIT': '76502015506074d3a3810bca9187c3c8bc31619fca50ee07785083b191e8cbfe',
    'DIALOGUE': 'f4be3db791023e7bbb051b2f0734b32cc5d1cfbf759e03b602367bc8edf205fb',
    'COMMAND1': '7c225a63b03345821188b801bd5411943a2375969de245eedbae7ae15465957f',
    'PHRASE11': '8652bc587c20ae4aac8ea382bd92803d0619e510c54c7f5ef489d72eccc3a0b3',
    'PHRASE12': 'e1a545221942ea13776c0ec40b1180a7b527b1fe35ca467bfa9616f4e2f45f53',
}
CASES = ((1, 79227, 79250, True, 4348, 409), (2, 101847, 101852, False, 4368, 413),
         (3, 107248, 107277, True, 4348, 409))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--prelude', type=Path, required=True)
    parser.add_argument('--route', type=Path, required=True)
    parser.add_argument('--driver', type=Path, required=True)
    args = parser.parse_args()
    root = args.evidence_root.resolve(strict=True)
    for relative, expected in EXPECTED.items():
        if sha(root / relative) != expected:
            parser.error(f'hash mismatch: {relative}')
    for path, expected in zip((args.prelude, args.route), INPUT_HASHES):
        if sha(path) != expected:
            parser.error('input script hash mismatch')
    log = (root / 'capture/autoplay.log').read_text()
    print('Engine driver SHA-256:', sha(args.driver))
    with tempfile.TemporaryDirectory(prefix='dune-condition686-') as tmp:
        tmp = Path(tmp)
        resources = []
        for name, expected in RESOURCE_HASHES.items():
            source = root / 'drive' / (name + '.HSQ')
            if sha(source) != expected:
                parser.error('resource hash mismatch: ' + name)
            dest = tmp / (name + '.data')
            dest.write_bytes(unhsq(source.read_bytes()))
            resources.append(str(dest))
        for serial, time, text_time, branch, expected_offset, expected_sentence in CASES:
            capture = root / f'capture/condition686-{serial:02}-entry.ds.bin'
            ds = capture.read_bytes()
            if len(ds) != 0x10000:
                raise ValueError('native DS capture must have 65536 bytes')
            dx, ip = ('FFFF', 'A7E8') if branch else ('0000', 'A7E3')
            pattern = rf'\[\s*{time} ms\] DSBRANCH[^\n]*id=686 dx={dx} ip={ip}'
            if not re.search(pattern, log):
                raise ValueError(f'native branch not found for case {serial}')
            native_si = 'E0E5' if branch else 'E0F9'
            pattern = rf'\[\s*{text_time} ms\] DSTEXT[^\n]*si={native_si} sentence={expected_sentence}'
            if not re.search(pattern, log):
                raise ValueError(f'native selected sentence not found for case {serial}')
            who = struct.unpack_from('<H', ds, 0x431b)[0]
            said = bool(ds[0xe0e5] & 0x80)
            query = struct.pack('<HBBBBH', 4348, who, 4, said, ds[0x4319], serial) + ds[:257]
            output = subprocess.check_output([str(args.driver.resolve(strict=True)), *resources,
                                              str(capture), str(tmp / 'engine-post.bin')], input=query)
            fields = output.decode().rstrip('\n').split('\t')
            if len(fields) != 21:
                raise ValueError('unexpected driver result')
            selected, sentence, action = map(int, fields[3:6])
            if (selected, sentence, action) != (expected_offset, expected_sentence, 0):
                raise ValueError(f'engine selection differs for case {serial}: {selected}, {sentence}, {action}')
            print(f'case {serial}: selector matches native branch and sentence; engine action {action}')
    print('Limits: no native action callback, text/pixel equality, runtime RNG or equivalent post-state comparison.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
