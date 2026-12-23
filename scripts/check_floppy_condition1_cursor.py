#!/usr/bin/env python3
"""Compare a retained native condition-1 commit with an injected engine state."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from check_floppy_condition686 import RESOURCE_HASHES
from dune_dat import unhsq


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('evidence-root', 'driver-dir', 'common-archive', 'out'):
        ap.add_argument('--' + name, type=Path, required=True)
    a = ap.parse_args()
    root, driver_dir, archive = (p.resolve(strict=True) for p in
                                 (a.evidence_root, a.driver_dir, a.common_archive))
    repo = Path(__file__).resolve().parents[1]
    subprocess.run(['python3', str(repo / 'scripts/check_floppy_condition_batch.py'),
                    '--evidence-root', str(root)], check=True)
    manifest_path = driver_dir / 'provenance.json'
    manifest = json.loads(manifest_path.read_text())
    driver = driver_dir / 'engine-caller'
    if sha(driver) != manifest['binary_sha256'] or sha(archive) != manifest['common_archive_sha256']:
        ap.error('driver or common archive differs from its manifest')
    for name, digest in manifest['objects'].items():
        if sha(driver_dir / name) != digest:
            ap.error('driver object differs from its manifest: ' + name)
    for name, digest in manifest['sources'].items():
        source = subprocess.check_output(['git', 'show', manifest['git_head'] +
                                          ':third_party/scummvm/engines/dune/' + name + '.cpp'], cwd=repo)
        if hashlib.sha256(source).hexdigest() != digest:
            ap.error('source differs from the manifest revision: ' + name)
    source = subprocess.check_output(['git', 'show', manifest['git_head'] +
                                     ':tests/regression/floppy-condition686-commit-driver.cpp'], cwd=repo)
    if hashlib.sha256(source).hexdigest() != manifest['driver_source_sha256']:
        ap.error('driver source differs from the manifest revision')

    label = 'condition001-true-001'
    trace = (root / 'capture/autoplay.log').read_text()
    if not re.search(r'BATCHENTRY name=' + label + r' id=1 selected=1 [^\n]* si=E123 ', trace):
        raise SystemExit('FAIL: original selected condition-1 trace missing')
    for ip in ('A870', 'A885', 'A8CB'):
        if not re.search(r'BATCHBOUND name=' + label + r' [^\n]* ip=' + ip + r' ', trace):
            raise SystemExit('FAIL: original commit boundary missing: ' + ip)
    entry_path = root / 'capture' / (label + '-entry.ds.bin')
    entry = entry_path.read_bytes()
    record, offset = 0xe123, 0xe123 - 0xcfe9
    speaker = struct.unpack_from('<H', entry, 0x431b)[0]
    flags, mask = entry[record], entry[0x4319]
    if len(entry) != 65536 or speaker != 16 or flags & 0x8f:
        raise SystemExit('FAIL: unexpected original condition-1 selector state')
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    resources = []
    for resource, digest in RESOURCE_HASHES.items():
        original = root / 'drive' / (resource + '.HSQ')
        if sha(original) != digest:
            ap.error('original resource differs: ' + resource)
        decoded = out / (resource + '.data')
        decoded.write_bytes(unhsq(original.read_bytes()))
        resources.append(str(decoded))
    inputs = [manifest_path, driver, archive, entry_path, root / 'capture/autoplay.log',
              *(root / 'capture' / (label + '-' + ip + '.ds.bin') for ip in ('ipA870', 'ipA8CB')),
              *(driver_dir / name for name in manifest['objects']),
              *(root / 'drive' / (r + '.HSQ') for r in RESOURCE_HASHES)]
    before_hashes = {str(path): sha(path) for path in inputs}
    query = struct.pack('<HBBBBH', offset, speaker, 4, 0, mask, 1) + entry[:257]
    after, before = out / 'after.bin', out / 'before.bin'
    output = subprocess.check_output([str(driver), *resources, str(entry_path), str(after), str(before)],
                                     input=query, timeout=30)
    fields = output.decode().rstrip('\n').split('\t')
    native_record_after = (root / 'capture' / (label + '-ipA8CB.ds.bin')).read_bytes()[record]
    if (len(fields) != 21 or int(fields[3]) != offset or int(fields[5]) != 0 or
            int(fields[6]) != flags or int(fields[9]) != native_record_after or
            int(fields[10]) != native_record_after or native_record_after != (flags | 0x80)):
        raise SystemExit('FAIL: engine did not select the expected action-zero record')
    diffs = {}
    for name, engine in (('ipA870', before), ('ipA8CB', after)):
        native = (root / 'capture' / (label + '-' + name + '.ds.bin')).read_bytes()[:0x1500]
        actual = engine.read_bytes()[:0x1500]
        if len(native) != 0x1500 or len(actual) != 0x1500:
            raise SystemExit('FAIL: incomplete commit snapshot')
        diffs[name] = [[i, x, y] for i, (x, y) in enumerate(zip(native, actual)) if x != y]
    if before_hashes != {str(path): sha(path) for path in inputs}:
        raise SystemExit('FAIL: an input changed during comparison')
    result = {'driver_git_head': manifest['git_head'], 'inputs_sha256': before_hashes,
              'bounded_state_differences': diffs, 'engine_record': int(fields[3]),
              'engine_sentence': int(fields[4]), 'engine_action': int(fields[5]),
              'dialogue_flags_before': flags, 'dialogue_flags_after': native_record_after,
              'engine_notebook_count': int(fields[12]), 'engine_notebook_word': int(fields[13]),
              'limits': 'Native text buffer unavailable; unsaved runtime and scene not compared.'}
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    if any(diffs.values()):
        raise SystemExit(f'FAIL: bounded commit state differs: {diffs}; evidence: {out}')
    print(f'PASS: condition-1 selection and bounded pre/post-commit state match; evidence: {out}')
    print('LIMITS: native text buffer unavailable; runtime RNG, full scene and notebook contents not compared')


if __name__ == '__main__':
    main()
