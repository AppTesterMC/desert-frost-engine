#!/usr/bin/env python3
"""Exercise native condition-1 startup's text-suppression branch."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ap = argparse.ArgumentParser(description=__doc__)
for name in ('evidence-root', 'native-code', 'out'):
    ap.add_argument('--' + name, type=Path, required=True)
ap.add_argument('--unicorn-dir', type=Path)
a = ap.parse_args()
if a.unicorn_dir:
    sys.path.insert(0, str(a.unicorn_dir))
import unicorn
from unicorn import x86_const as x


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


root, code_path = a.evidence_root.resolve(strict=True), a.native_code.resolve(strict=True)
repo = Path(__file__).resolve().parents[1]
subprocess.run(['python3', str(repo / 'scripts/check_floppy_condition_batch.py'),
                '--evidence-root', str(root)], check=True)
if sha(code_path) != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
    raise SystemExit('unexpected original floppy code segment')
label = 'condition001-true-001'
entry_path = root / 'capture' / (label + '-entry.ds.bin')
text_path = root / 'capture' / (label + '-text.ds.bin')
entry, captured = entry_path.read_bytes(), text_path.read_bytes()
if (len(entry) != 65536 or len(captured) != 65536 or entry[0xc6] != 0x80 or
        struct.unpack_from('<H', entry, 0x4313)[0] != 0xa1f7 or
        captured[0xc6] != 0x80 or struct.unpack_from('<H', captured, 0x4313)[0] != 0xa1f7 or
        entry[0xe123] & 0x10 or captured[0xe123] != entry[0xe123] or
        any(captured[0xa1f7:0xa516])):
    raise SystemExit('unexpected startup selector or captured text-buffer state')
code = code_path.read_bytes()
inputs = [code_path, entry_path, text_path, root / 'prelaunch.json', root / 'result.json',
          root / 'capture/autoplay.log']
before = {str(p): sha(p) for p in inputs}
results = []
for flag, expected in ((0x80, False), (0, True)):
    state = bytearray(entry)
    state[0xc6] = flag
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x50000)
    cpu.mem_write(0x10000, code)
    cpu.mem_write(0x10000 + 0x9583, b'\xc3')  # observe, then stub native text construction
    cpu.mem_write(0x30000, bytes(state))
    for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                       (x.UC_X86_REG_SS, 0x5000), (x.UC_X86_REG_SP, 0xf000),
                       (x.UC_X86_REG_SI, 0xe123)):
        cpu.reg_write(reg, value)
    visited = []

    def observe(uc, address, size, data):
        ip = address - 0x10000
        if ip in (0xa82c, 0xa85b, 0x9583, 0xa865):
            visited.append(ip)
        if ip == 0xa865:
            uc.emu_stop()

    cpu.hook_add(unicorn.UC_HOOK_CODE, observe)
    cpu.emu_start(0x1a801, 0x20000, count=500)
    invoked = 0x9583 in visited
    expected_path = [0xa82c, 0xa85b] + ([0x9583] if expected else []) + [0xa865]
    if visited != expected_path or invoked != expected:
        raise SystemExit(f'FAIL: flag {flag:#x}, visited {visited}, expected text call {expected}')
    results.append({'ds_c6': flag, 'text_constructor_called': invoked, 'visited': visited})
if before != {str(p): sha(p) for p in inputs}:
    raise SystemExit('input changed during comparison')
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=False)
(out / 'result.json').write_text(json.dumps({'inputs_sha256': before, 'results': results,
    'limits': 'Native isolated branch; counterfactual flag and stubbed text constructor; no full scene.'}, indent=2) + '\n')
print(f'PASS: captured flag suppresses native text construction; clearing it reaches the constructor; evidence: {out}')
print('LIMITS: isolated branch and stubbed constructor; no native text or full-scene equivalence')
