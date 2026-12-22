#!/usr/bin/env python3
"""Compare one retained floppy batch with a private condition adapter.

This checks injected selector states, not full scenes or runtime-RNG parity.
Original assets and the locally built adapter must be supplied separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from dune_dat import unhsq
from check_floppy_condition686 import RESOURCE_HASHES

MANIFEST_SHA = '794cb0907dfcee6e2a557b61f4665d9fd37c0183964c02a92f0e9d8486d228ae'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--driver-dir', type=Path, required=True)
    parser.add_argument('--common-archive', type=Path,
                        help='optional retained common archive to check against the build manifest')
    args = parser.parse_args()
    root = args.evidence_root.resolve(strict=True)
    driver_dir = args.driver_dir.resolve(strict=True)
    here = Path(__file__).resolve().parent
    subprocess.run(['python3', str(here / 'check_floppy_condition_batch.py'),
                    '--evidence-root', str(root)], check=True)
    manifest_path = driver_dir / 'provenance.json'
    if sha(manifest_path) != MANIFEST_SHA:
        parser.error('driver manifest differs from the retained build')
    manifest = json.loads(manifest_path.read_text())
    driver = driver_dir / 'engine-caller'
    if sha(driver) != manifest['binary_sha256']:
        parser.error('driver binary differs from its manifest')
    for name, digest in manifest['objects'].items():
        if sha(driver_dir / name) != digest:
            parser.error('driver object differs from its manifest: ' + name)
    repo = here.parent
    for name, digest in manifest['sources'].items():
        relative = 'third_party/scummvm/engines/dune/' + name + '.cpp'
        source = subprocess.check_output(['git', 'show', manifest['git_head'] + ':' + relative], cwd=repo)
        if hashlib.sha256(source).hexdigest() != digest:
            parser.error('recorded source differs from the recorded revision: ' + name)
    driver_source = subprocess.check_output(
        ['git', 'show', manifest['git_head'] + ':tests/regression/floppy-condition686-commit-driver.cpp'], cwd=repo)
    if hashlib.sha256(driver_source).hexdigest() != manifest['driver_source_sha256']:
        parser.error('recorded driver source differs from the recorded revision')
    if args.common_archive and sha(args.common_archive) != manifest['common_archive_sha256']:
        parser.error('common archive differs from its manifest')
    log = (root / 'capture/autoplay.log').read_text()
    rows = re.findall(r'BATCHENTRY name=(\S+) id=(\d+) selected=([01]) '
                      r'[^\n]* si=([0-9A-F]{4}) ', log)
    if len(rows) != 29:
        raise SystemExit('FAIL batch engine: missing recorded selector cases')
    matched, commit_matches, unresolved = 0, [], []
    with tempfile.TemporaryDirectory(prefix='dune-batch-engine-') as name:
        tmp = Path(name)
        resources = []
        for resource, digest in RESOURCE_HASHES.items():
            original = root / 'drive' / (resource + '.HSQ')
            if sha(original) != digest:
                parser.error('original resource differs: ' + resource)
            decoded = tmp / (resource + '.data')
            decoded.write_bytes(unhsq(original.read_bytes()))
            resources.append(str(decoded))
        dialogue_size = (tmp / 'DIALOGUE.data').stat().st_size
        for serial, (label, ident, selected, si) in enumerate(rows, 1):
            record = int(si, 16)
            offset = record - 0xcfe9
            entry_path = root / 'capture' / (label + '-entry.ds.bin')
            entry = entry_path.read_bytes()
            speaker = struct.unpack_from('<H', entry, 0x431b)[0]
            flags, mask = entry[record], entry[0x4319]
            if offset < 272 or offset + 4 > dialogue_size or speaker > 255:
                raise SystemExit('FAIL batch engine: unsupported selector context: ' + label)
            if (flags & 0x80) and not (flags & 0x40) and (flags & mask):
                raise SystemExit('FAIL batch engine: adapter would skip before evaluating: ' + label)
            query = struct.pack('<HBBBBH', offset, speaker, 4, int(bool(flags & 0x80)), mask, serial) + entry[:257]
            after, before = tmp / 'after.bin', tmp / 'before.bin'
            output = subprocess.check_output([str(driver), *resources, str(entry_path), str(after), str(before)],
                                             input=query, timeout=30)
            fields = output.decode().rstrip('\n').split('\t')
            if len(fields) != 21 or (int(fields[3]) == offset) != (selected == '1'):
                raise SystemExit('FAIL batch engine: selected-record comparison differs: ' + label)
            matched += 1
            if selected != '1':
                continue
            if ident == '1':
                # This capture has no usable text buffer and a bounded state
                # difference. Do not turn either into an asserted verdict.
                unresolved.append(label)
                continue
            if ident not in ('681', '686', '691') or int(fields[5]) != 0:
                raise SystemExit('FAIL batch engine: unexpected selected case: ' + label)
            native_text = (root / 'capture' / (label + '-text.ds.bin')).read_bytes()[0xa1f7:0xa516]
            if b'\xff' not in native_text or native_text.split(b'\xff', 1)[0] != bytes.fromhex(fields[8]):
                raise SystemExit('FAIL batch engine: expanded text differs: ' + label)
            for suffix, engine in (('ipA870', before), ('ipA8CB', after)):
                native = (root / 'capture' / (label + '-' + suffix + '.ds.bin')).read_bytes()[:0x1500]
                if native != engine.read_bytes()[:0x1500]:
                    raise SystemExit('FAIL batch engine: bounded commit state differs: ' + label)
            commit_matches.append(int(ident))
    if matched != 29 or sorted(commit_matches) != [681, 686, 691] or len(unresolved) != 1:
        raise SystemExit('FAIL batch engine: expected coverage differs')
    print('PASS 29 selected-record comparisons; text and bounded commit state match for 681, 686 and 691')
    print('Unresolved: condition 1 text buffer and its bounded state difference. '
          'Common archive and headers were not independently rebuilt; scene and runtime RNG are unmatched.')
    if not args.common_archive:
        print('The retained common archive was not supplied for a separate hash check.')


if __name__ == '__main__':
    main()
