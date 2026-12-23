#!/usr/bin/env python3
"""Replay the original condition-1 notebook write and compare the engine word."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


ap = argparse.ArgumentParser(description=__doc__)
for name in ('evidence-root', 'driver-dir', 'common-archive', 'native-code', 'out'):
    ap.add_argument('--' + name, type=Path, required=True)
ap.add_argument('--unicorn-dir', type=Path)
a = ap.parse_args()
if a.unicorn_dir:
    sys.path.insert(0, str(a.unicorn_dir))
import unicorn
from unicorn import x86_const as x

root, code_path = a.evidence_root.resolve(strict=True), a.native_code.resolve(strict=True)
repo = Path(__file__).resolve().parents[1]
label = 'condition001-true-001'
pre_path = root / 'capture' / (label + '-ipA885.ds.bin')
post_path = root / 'capture' / (label + '-ipA8CB.ds.bin')
trace_path = root / 'capture/autoplay.log'
inputs = [code_path, pre_path, post_path, trace_path, root / 'prelaunch.json', root / 'result.json']
before = {str(p): sha(p) for p in inputs}
if before[str(code_path)] != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
    raise SystemExit('unexpected original floppy code segment')
trace = trace_path.read_text()
line = next((line for line in trace.splitlines() if 'BATCHBOUND name=' + label in line
             and 'ip=A885 ' in line), '')
registers = dict(re.findall(r'\b(si|ax|bx|dx)=([0-9A-Fa-f]{4})\b', line))
if registers != {'si': 'E123', 'ax': '0000', 'bx': '0047', 'dx': '0001'}:
    raise SystemExit('unexpected captured original instruction boundary: ' + line)
pre, post, code = pre_path.read_bytes(), post_path.read_bytes(), code_path.read_bytes()
if len(pre) != 65536 or len(post) != 65536:
    raise SystemExit('incomplete native state capture')
ptr = struct.unpack_from('<H', pre, 0x11ca)[0]
if ptr != 0x00af or pre[0xe123] != 0 or post[0xe123] != 0x80:
    raise SystemExit('unexpected original notebook cursor or dialogue flags')
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=False)
subprocess.run([sys.executable, str(repo / 'scripts/check_floppy_condition1_cursor.py'),
                '--evidence-root', str(root), '--driver-dir', str(a.driver_dir.resolve()),
                '--common-archive', str(a.common_archive.resolve()), '--out', str(out / 'engine')], check=True)
engine_path = out / 'engine/result.json'
engine = json.loads(engine_path.read_text())
cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
cpu.mem_map(0x10000, 0x50000)
cpu.mem_write(0x10000, code)
cpu.mem_write(0x30000, pre)
for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                   (x.UC_X86_REG_SS, 0x5000), (x.UC_X86_REG_SP, 0xf000),
                   (x.UC_X86_REG_SI, 0xe123), (x.UC_X86_REG_AX, 0),
                   (x.UC_X86_REG_BX, 0x47), (x.UC_X86_REG_DX, 1)):
    cpu.reg_write(reg, value)
cpu.emu_start(0x1a885, 0x1a8cb, count=500)
word = int.from_bytes(cpu.mem_read(0x10000 + ptr, 2), 'little')
state = bytes(cpu.mem_read(0x30000, 0x1500))
flag = cpu.mem_read(0x30000 + 0xe123, 1)[0]
if (cpu.reg_read(x.UC_X86_REG_IP) != 0xa8cb or state != post[:0x1500] or flag != post[0xe123]
        or engine['engine_notebook_count'] != 1 or word != engine['engine_notebook_word']):
    raise SystemExit('FAIL: original replay and engine notebook write do not match')
if before != {str(p): sha(p) for p in inputs}:
    raise SystemExit('FAIL: an input changed during comparison')
result = {'inputs_sha256': before, 'engine_result_sha256': sha(engine_path),
          'driver_git_head': engine['driver_git_head'], 'native_replayed_notebook_word': word,
          'engine_notebook_word': engine['engine_notebook_word'], 'native_cursor_before': ptr,
          'native_cursor_after': struct.unpack_from('<H', state, 0x11ca)[0],
          'bounded_state_matches_capture': True, 'native_record_flag_after': flag,
          'limits': 'Native CS notebook word is re-executed from captured DS, not directly captured; '
                    'complete notebook, runtime, dialogue display, and full scene remain unverified.'}
(out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
print(f'PASS: original instruction replay and engine write notebook word {word}; evidence: {out}')
print('LIMITS:', result['limits'])
