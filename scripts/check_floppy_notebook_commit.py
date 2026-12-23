#!/usr/bin/env python3
"""Compare staged original and engine floppy dialogue journal commits."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ap = argparse.ArgumentParser(description=__doc__)
for name in ('native-code', 'snapshot', 'resource-dir', 'driver', 'out'):
    ap.add_argument('--' + name, type=Path, required=True)
ap.add_argument('--unicorn-dir', type=Path)
args = ap.parse_args()
if args.unicorn_dir:
    sys.path.insert(0, str(args.unicorn_dir))
import unicorn
from unicorn import x86_const as x

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

code, base = args.native_code.read_bytes(), args.snapshot.read_bytes()
if hashlib.sha256(code).hexdigest() != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
    raise SystemExit('unexpected original code segment')
if hashlib.sha256(base).hexdigest() != '9580279d9a3eee4b87a98d43eee374044c51f293b35311f6d7fe88e81d1e5f40':
    raise SystemExit('unexpected original snapshot')
resources = [args.resource_dir / (name + '.data') for name in ('CONDIT', 'DIALOGUE', 'COMMAND1', 'PHRASE11', 'PHRASE12')]
inputs = [args.native_code, args.snapshot, args.driver, *resources]
before = {str(p): sha(p) for p in inputs}
args.out.mkdir(parents=True, exist_ok=False)
record, start = 0xe123, 0xcfe9
offset = record - start
speaker = struct.unpack_from('<H', base, 0x431b)[0]
results = []
for index, (topic, said) in enumerate(((0, 0), (4, 0), (0x10, 0), (0x20, 0), (4, 1), (0, 1)), 1):
    state = bytearray(base)
    state[record] = (state[record] & 0x7f) | (0x80 if said else 0)
    state[record + 2] = (state[record + 2] & 0xc3) | topic
    input_path = args.out / f'{index}.ds.bin'
    input_path.write_bytes(state)
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_write(0x10000, code)
    cpu.mem_write(0x30000, bytes(state))
    for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                       (x.UC_X86_REG_ES, 0x3000), (x.UC_X86_REG_SS, 0x3000),
                       (x.UC_X86_REG_SP, 0xf000), (x.UC_X86_REG_SI, record)):
        cpu.reg_write(reg, value)
    old = struct.unpack_from('<H', state, 0x11ca)[0]
    cpu.emu_start(0x1a885, 0x1a8b3, count=1000)
    if cpu.reg_read(x.UC_X86_REG_IP) != 0xa8b3:
        raise SystemExit('native commit boundary not reached')
    native_cursor = int.from_bytes(cpu.mem_read(0x311ca, 2), 'little')
    native_count = int(native_cursor == old + 2)
    native_word = int.from_bytes(cpu.mem_read(0x10000 + old, 2), 'little') if native_count else 0
    query = struct.pack('<HBBBBH', offset, speaker, 4, said, 0, index) + state[:257]
    after_path, before_path = args.out / f'{index}-after.bin', args.out / f'{index}-before.bin'
    run = subprocess.run([str(args.driver), *(str(p) for p in resources), str(input_path), str(after_path), str(before_path)], input=query, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    fields = run.stdout.decode().rstrip('\n').split('\t')
    if len(fields) != 21 or int(fields[3]) != offset:
        raise SystemExit(f'engine did not select staged case {index}')
    actual = (int.from_bytes(after_path.read_bytes()[0x11ca:0x11cc], 'little'), int(fields[12]), int(fields[13]))
    expected = (native_cursor, native_count, native_word)
    if actual != expected:
        raise SystemExit(f'case {index}: engine {actual} != native {expected}')
    results.append({'topic_flags': topic, 'already_said': bool(said), 'cursor': native_cursor,
                    'journal_count': native_count, 'journal_word': native_word})
if before != {str(p): sha(p) for p in inputs}:
    raise SystemExit('an input changed during the comparison')
(args.out / 'result.json').write_text(json.dumps({'input_sha256': before, 'results': results}, indent=2) + '\n')
print('PASS: six staged original/engine floppy journal commit controls')
print('LIMITS: injected state; no full scene, original save/load, RNG or other-edition parity')
