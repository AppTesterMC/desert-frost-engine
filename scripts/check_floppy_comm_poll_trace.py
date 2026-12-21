#!/usr/bin/env python3
"""Check a retained, instrumented floppy COMM trace against its code bytes.

This verifies the recorded sequence, not a universal input-poll frequency or
an engine/original equivalence claim. Original game files are not included.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
CODE_SHA = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
WRITER = bytes.fromhex('e8900ca30000')
GENERATOR = bytes.fromhex('52a14afcbad1cbf7e240a34afc8ac48ae25ac3')
EVENT = re.compile(r'^\[\s*(\d+) ms\] POLLTRACE cycle=(\d+) ip=(\w+) .*?'
                   r'stack=(\w+) ax=(\w+) .*?w00=(\w+) seed=(\w+) .*?'
                   r'ctx=(\d+) sender=(\d+) flag=(\d+) mask=(\w+)$')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise SystemExit('FAIL: ' + message)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('log', 'code', 'exe', 'runtime', 'runtime-exe'):
        p.add_argument('--' + arg, type=Path, required=True)
    p.add_argument('--driver', type=Path,
                   help='linked dos-rng-carry-driver; compare the engine generator for each observed seed')
    a = p.parse_args()
    check(sha(a.exe) == EXE_SHA and sha(a.runtime_exe) == EXE_SHA, 'original EXE hashes')
    check(sha(a.code) == CODE_SHA, 'retained code segment hash')
    code, runtime = a.code.read_bytes(), a.runtime.read_bytes()
    for offset, expected in ((0xd22e, WRITER), (0xdec1, GENERATOR)):
        check(code[offset:offset + len(expected)] == expected, 'retained instruction bytes')
        check(runtime[0x1700 + offset:0x1700 + offset + len(expected)] == expected,
              'separate runtime instruction bytes')
    calls, returns, selectors, branches = [], [], [], []
    for line in a.log.read_text().splitlines():
        branch = re.search(r'DSBRANCH cycle=(\d+) si=([0-9A-F]+) id=143 dx=([0-9A-F]+) ip=(\w+)', line)
        if branch:
            branches.append(branch.groups())
        m = EVENT.match(line)
        if not m:
            continue
        ms, cycle, ip, stack, ax, word, seed, ctx, sender, flag, mask = m.groups()
        event = dict(ms=int(ms), cycle=int(cycle), ip=ip, stack=int(stack, 16),
                     ax=int(ax, 16), word=int(word, 16), seed=int(seed, 16),
                     ctx=int(ctx), sender=int(sender), flag=int(flag), mask=int(mask, 16))
        if ip == 'DEC1':
            calls.append(event)
        elif ip == 'DECB':
            returns.append(event)
        elif ip == 'A7DD' and event['ax'] == 143:
            selectors.append(event)
    check(len(calls) > 1 and len(calls) == len(returns), 'captured RNG call/return counts')
    check(len(selectors) == 1, 'one captured condition-143 selector')
    check(len(branches) == 1 and branches[0][1] == f"{selectors[0]['stack']:04X}" and
          int(branches[0][0]) > selectors[0]['cycle'], 'captured selector branch')
    driver_rows = None
    if a.driver:
        output = subprocess.check_output([str(a.driver.resolve(strict=True)), 'raw', 'dos'], text=True)
        rows = output.splitlines()
        check(len(rows) == 65536, 'engine RNG driver seed count')
        try:
            driver_rows = [tuple(int(value, 16) for value in row.split()) for row in rows]
        except ValueError:
            raise SystemExit('FAIL: invalid engine RNG driver output') from None
        check(all(len(row) == 2 for row in driver_rows), 'engine RNG driver row shape')
    for i, (call, ret) in enumerate(zip(calls, returns)):
        product = call['seed'] * 0xcbd1
        new_seed = (product + 1) & 0xffff
        new_word = (new_seed >> 8) | (((product >> 16) & 0xff) << 8)
        check(call['stack'] == 0xd231 and call['cycle'] < ret['cycle'], f'call {i} return site/order')
        check(ret['ax'] == new_seed, f'call {i} generator low word')
        if driver_rows is not None:
            check(driver_rows[call['seed']] == (new_word, new_seed), f'call {i} engine generator')
        if i + 1 < len(calls):
            nxt = calls[i + 1]
            check(ret['cycle'] < nxt['cycle'] and nxt['seed'] == new_seed and nxt['word'] == new_word,
                  f'call {i} next seed and rolling word')
        else:
            sel = selectors[0]
            check(ret['cycle'] < sel['cycle'] and sel['seed'] == new_seed and sel['word'] == new_word,
                  'last computed seed/word at selector')
    print(json.dumps({'calls': len(calls), 'first_ms': calls[0]['ms'], 'last_ms': calls[-1]['ms'],
                      'selector': selectors[0], 'branch_dx': int(branches[0][2], 16),
                      'log_sha256': sha(a.log), 'engine_driver_sha256': sha(a.driver) if a.driver else None,
                      'limits': 'Observed sites/window only; D231 stores inferred from bytes, return site '
                                'and adjacent samples. Native seed and input timing are not matched '
                                'to the engine. Driver comparison covers individual generator calls, '
                                'not engine scheduling. The separate runtime is not a full segment match.'}, indent=2))


if __name__ == '__main__':
    main()
