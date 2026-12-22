#!/usr/bin/env python3
"""Compare three retained floppy condition-686 dialogue commit boundaries.

The original executable, captures and other game data are supplied separately.
This is not a full scene, saved-file, RNG-lockstep or condition parity test.
"""
import argparse
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from dune_dat import unhsq
from check_floppy_condition686 import RESOURCE_HASHES, sha

EXPECTED = {
    'drive/DUNEPRG.EXE': '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7',
    'drive/DUNE21S1.SAV': '3cb774752ceb8e530d520edb63ceaa4518b79cf389c5b5347521c5fc7d24e126',
    'host/Program.cs': '4e16ba43d4256c2f3a6b295c453c546b6e6321a5c5aa33974cdf09217e6f44c5',
    'host/bin/Release/net10.0/DuneAutoplay.dll': '7dea8e8fbb45f793da1e66bac65a0f1bfca8acbc4e400bb9f18b12d62cce7682',
    'prelude-newgame.script': 'e1b9cc31b60ff43b509040be404284548d1085606740bb09aa7e3dc392264bde',
    'recur.script': '7365253fa40a597571ae10e52d7280ee3b633132c7f7d97b06df89afcd264593',
    'capture/autoplay.log': 'f553b0039b0a09dd22cdda100595dda33abcc0b5f3dfa2126f2a91dd8b56f88a',
    'capture/condition686-01-entry.ds.bin': '985dc0ad98f7e4c6542233cd3ddf1a95324c7a70c0eb83f76b8942be816f4ebf',
    'capture/condition686-01-native-visible.ds.bin': '9a7d95b8b03ad47dccbc8fec6c044479198115da36e8bc66158196e67a204497',
    'capture/condition686-01-ipA870.ds.bin': '8e768fc7da8ae4be6d4bfe05a6ff16e6e1cc20a77158374402734bf673821a6c',
    'capture/condition686-01-ipA885.ds.bin': '8e768fc7da8ae4be6d4bfe05a6ff16e6e1cc20a77158374402734bf673821a6c',
    'capture/condition686-01-ipA8CB.ds.bin': '8e768fc7da8ae4be6d4bfe05a6ff16e6e1cc20a77158374402734bf673821a6c',
    'capture/condition686-02-entry.ds.bin': '0af1901643a4203f19a1487f9dbf7d1a3f1aba737e2bff132c489461b7946998',
    'capture/condition686-02-native-visible.ds.bin': 'a8a662be56d71343f7eb9601849d10d01187ec9ad35a6582d5a92e3b4252eb2e',
    'capture/condition686-02-ipA870.ds.bin': 'fe6df076356650cae4e8039fa6a3d5721c3991aa85a71f07c962baa6352ce047',
    'capture/condition686-02-ipA885.ds.bin': 'fe6df076356650cae4e8039fa6a3d5721c3991aa85a71f07c962baa6352ce047',
    'capture/condition686-02-ipA8CB.ds.bin': 'fe6df076356650cae4e8039fa6a3d5721c3991aa85a71f07c962baa6352ce047',
    'capture/condition686-03-entry.ds.bin': '7e2d108980e4eb0b47840b184a5c5f7e82595c147ece292cae7f9984f7d3c29a',
    'capture/condition686-03-native-visible.ds.bin': '50b60b11b582717f3a1e4292f97a2e0e288300274978dfd52bb5280a68e2daaf',
    'capture/condition686-03-ipA870.ds.bin': '407e668f3b4e6f2d0c09703c6dad0a3b7db83d209a3955df6e16d332446c6e86',
    'capture/condition686-03-ipA885.ds.bin': '407e668f3b4e6f2d0c09703c6dad0a3b7db83d209a3955df6e16d332446c6e86',
    'capture/condition686-03-ipA8CB.ds.bin': '407e668f3b4e6f2d0c09703c6dad0a3b7db83d209a3955df6e16d332446c6e86',
}
CASES = ((1, 79227, 79250, True, 4348, 409, 0xe0e5),
         (2, 101847, 101852, False, 4368, 413, 0xe0f9),
         (3, 107248, 107277, True, 4348, 409, 0xe0e5))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--driver', type=Path, required=True)
    args = parser.parse_args()
    root = args.evidence_root.resolve(strict=True)
    for path, digest in EXPECTED.items():
        if sha(root / path) != digest:
            parser.error('evidence hash mismatch: ' + path)
    log = (root / 'capture/autoplay.log').read_text()
    print('Engine driver SHA-256:', sha(args.driver))
    with tempfile.TemporaryDirectory(prefix='dune-condition686-commit-') as tmp:
        tmp = Path(tmp)
        resources = []
        for name, digest in RESOURCE_HASHES.items():
            encoded = root / 'drive' / (name + '.HSQ')
            if sha(encoded) != digest:
                parser.error('resource hash mismatch: ' + name)
            decoded = tmp / (name + '.data')
            decoded.write_bytes(unhsq(encoded.read_bytes()))
            resources.append(str(decoded))
        for serial, time, text_time, branch, expected_offset, sentence, target in CASES:
            prefix = root / f'capture/condition686-{serial:02}'
            entry = Path(str(prefix) + '-entry.ds.bin')
            data = entry.read_bytes()
            pre = Path(str(prefix) + '-ipA885.ds.bin').read_bytes()
            post = Path(str(prefix) + '-ipA8CB.ds.bin').read_bytes()
            visible = Path(str(prefix) + '-native-visible.ds.bin').read_bytes()
            if any(len(x) != 0x10000 for x in (data, pre, post, visible)):
                raise ValueError(f'case {serial}: invalid DS length')
            expected_dx, expected_ip = ('FFFF', 'A7E8') if branch else ('0000', 'A7E3')
            if not re.search(rf'\[\s*{time} ms\] DSBRANCH[^\n]*id=686 dx={expected_dx} ip={expected_ip}', log):
                raise ValueError(f'case {serial}: native branch missing')
            if not re.search(rf'\[\s*{text_time} ms\] DSTEXT[^\n]*si={target:04X} sentence={sentence}', log):
                raise ValueError(f'case {serial}: native sentence missing')
            pattern = rf'C686BOUND serial={serial} cycle=(\d+) ip=(A870|A885|A8CB) si=([0-9A-F]{{4}})'
            bounds = re.findall(pattern, log)
            if len(bounds) != 3 or [b[1] for b in bounds] != ['A870', 'A885', 'A8CB']:
                raise ValueError(f'case {serial}: native action/commit trace missing')
            if [int(b[2], 16) for b in bounds] != [target, target, target + 4] or int(bounds[1][0]) - int(bounds[0][0]) != 3:
                raise ValueError(f'case {serial}: native zero-action path not established')
            if not (data[0xe0e5] & 0x80) or not (pre[target] & 0x80):
                raise ValueError(f'case {serial}: target record was not already said')
            if pre[target] & 15:
                raise ValueError(f'case {serial}: native action is nonzero')
            who = struct.unpack_from('<H', data, 0x431b)[0]
            query = struct.pack('<HBBBBH', 4348, who, 4, bool(data[0xe0e5] & 0x80), data[0x4319], serial) + data[:257]
            engine_pre, engine_post = tmp / 'engine-pre.bin', tmp / 'engine-post.bin'
            raw = subprocess.check_output([str(args.driver.resolve(strict=True)), *resources, str(entry),
                                           str(engine_post), str(engine_pre)], input=query)
            fields = raw.decode().rstrip('\n').split('\t')
            if len(fields) != 21 or tuple(map(int, fields[3:6])) != (expected_offset, sentence, 0):
                raise ValueError(f'case {serial}: engine selection/action mismatch')
            text = visible[0xa1f7:0xa516]
            if b'\xff' not in text or text.split(b'\xff', 1)[0] != bytes.fromhex(fields[8]):
                raise ValueError(f'case {serial}: native text buffer differs')
            epre, epost = engine_pre.read_bytes(), engine_post.read_bytes()
            if len(epre) != 0x1500 or len(epost) != 0x1500 or pre[:0x1500] != epre or post[:0x1500] != epost:
                raise ValueError(f'case {serial}: DS bytes differ at commit boundary')
            if pre[:0x1500] != post[:0x1500] or epre != epost or pre[target] != int(fields[10]) or post[target] != int(fields[10]):
                raise ValueError(f'case {serial}: expected unchanged state/record flags')
            before_rng, after_rng = struct.unpack_from('<H', data, 0xfc48)[0], struct.unpack_from('<H', pre, 0xfc48)[0]
            print(f'case {serial}: branch, action, text and commit DS match; native masked RNG {before_rng:04x}->{after_rng:04x}')
    print('Limits: already-said samples; no actual saved-file or same-scene/runtime-RNG parity; driver source provenance must be established separately.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
