#!/usr/bin/env python3
"""Verify one retained original floppy condition-observation batch.

This verifies the captured artifacts and their recorded branches only. It
does not compare the engine, validate the original emulator, or establish
complete gameplay outcomes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

PRELAUNCH_SHA = '8c16f7e120cf7d5b0f39a367e8e3a9638c82af7e8e7b8711a3a2e15184d6cd64'
RESULT_SHA = '20390ceada20e63c7830989d6a2ca3055287c84a8c1489907625062cf04ba607'
TRACE_SHA = 'cf54e8952f0798d4664a6cfa71db372ce045b4e1d3f231c627700058b8b50dd6'
IDS = {1, 27, 85, 141, 142, 143, 144, 156, 208, 209, 210, 211, 212,
       213, 214, 215, 681, 682, 683, 684, 685, 686, 687, 688, 689, 690, 691}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence-root', type=Path, required=True)
    root = parser.parse_args().evidence_root.resolve(strict=True)
    if sha(root / 'prelaunch.json') != PRELAUNCH_SHA or sha(root / 'result.json') != RESULT_SHA:
        parser.error('retained manifest differs from the recorded batch')
    pre = json.loads((root / 'prelaunch.json').read_text())
    result = json.loads((root / 'result.json').read_text())
    if (result['exit_code'] != 0 or result['changed_prelaunch_files'] or
            result['post_sha256'] != pre['sha256'] or result['trace_sha256'] != TRACE_SHA or
            sha(root / 'capture/autoplay.log') != TRACE_SHA):
        raise SystemExit('FAIL batch: pre/post manifest or trace differs')
    for relative, digest in pre['sha256'].items():
        if sha(root / relative) != digest:
            raise SystemExit('FAIL batch: input or observer changed: ' + relative)
    captures = result['capture_sha256']
    if len(captures) != 45:
        raise SystemExit('FAIL batch: unexpected number of captured snapshots')
    for relative, digest in captures.items():
        if sha(root / relative) != digest:
            raise SystemExit('FAIL batch: snapshot changed: ' + relative)
    log = (root / 'capture/autoplay.log').read_text()
    rows = re.findall(r'BATCHENTRY name=(\S+) id=(\d+) selected=([01]) '
                      r'cycle=\d+ si=([0-9A-F]{4}) branchSI=([0-9A-F]{4}) flags=([0-9A-F]{2})', log)
    if len(rows) != 29 or {int(row[1]) for row in rows} != IDS:
        raise SystemExit('FAIL batch: recorded branches differ')
    seen = set()
    for name, ident, selected, si, branch_si, flags in rows:
        key = (int(ident), selected)
        if key in seen or int(si, 16) != int(branch_si, 16):
            raise SystemExit('FAIL batch: duplicate outcome or changed record pointer')
        seen.add(key)
        entry = (root / 'capture' / (name + '-entry.ds.bin')).read_bytes()
        if len(entry) != 0x10000 or entry[int(si, 16)] != int(flags, 16):
            raise SystemExit('FAIL batch: entry snapshot differs from its trace')
    complete = [name for name, _, selected, *_ in rows if selected == '1' and
                all((root / 'capture' / (name + '-' + suffix + '.ds.bin')).is_file()
                    for suffix in ('text', 'ipA870', 'ipA885', 'ipA8CB'))]
    if len(complete) != 4:
        raise SystemExit('FAIL batch: selected-line checkpoint count differs')
    print('PASS retained original floppy batch: 29 branches, 27 IDs, 4 selected commit sequences')
    print('Limits: original-only scripted observations; result exit was recorded after the run. '
          'No engine, complete scene, RNG or gameplay-outcome parity is established.')


if __name__ == '__main__':
    main()
