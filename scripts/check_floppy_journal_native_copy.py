#!/usr/bin/env python3
"""Check the original floppy's fixed-size journal copy at save and load.

Requires a separately obtained floppy code-segment dump and Unicorn. This
isolates two copy sequences; it is not a full save/load or gameplay test.
"""
import argparse
import hashlib
from pathlib import Path
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--code', required=True, type=Path)
parser.add_argument('--unicorn-dir', type=Path)
args = parser.parse_args()
if args.unicorn_dir:
    sys.path.insert(0, str(args.unicorn_dir))
import unicorn
from unicorn import x86_const as x

code = args.code.read_bytes()
expected = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
if hashlib.sha256(code).hexdigest() != expected:
    raise SystemExit('Original floppy code-segment hash does not match the retained reference')

CS, DATA, STACK = 0x1000, 0x2000, 0x3000
offset, size, destination = 0xaf, 0xa2, 0x200
for words in (0, 15, 80, 81):
    # Distinct bytes after the nominal cursor make tail loss observable. The
    # synthetic cursor is contextual; the isolated copy never consults it.
    block = bytes((i * 37 + 19) & 0xff for i in range(size))
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_write(CS << 4, code)
    cpu.mem_write((CS << 4) + offset, block)
    cpu.mem_write((DATA << 4) + destination - 1, bytes([0x5a]) + bytes(size) + bytes([0xa5]))
    cpu.mem_write((DATA << 4) + 0x11ca, (offset + words * 2).to_bytes(2, 'little'))
    for reg, value in ((x.UC_X86_REG_CS, CS), (x.UC_X86_REG_DS, DATA),
                       (x.UC_X86_REG_ES, DATA), (x.UC_X86_REG_SS, STACK),
                       (x.UC_X86_REG_SP, 0xff00), (x.UC_X86_REG_DI, destination),
                       (x.UC_X86_REG_EFLAGS, 2)):
        cpu.reg_write(reg, value)
    cpu.emu_start((CS << 4) + 0xb34f, (CS << 4) + 0xb359, count=1000)
    if cpu.reg_read(x.UC_X86_REG_IP) != 0xb359:
        raise SystemExit('Save copy did not reach its boundary')
    copied = bytes(cpu.mem_read((DATA << 4) + destination - 1, size + 2))
    if copied != bytes([0x5a]) + block + bytes([0xa5]):
        raise SystemExit(f'Save block or guard mismatch at {words} words')

    # Run the native inverse copy from the saved buffer into the code segment.
    cpu.mem_write((CS << 4) + offset, bytes(size))
    cpu.reg_write(x.UC_X86_REG_DS, DATA)
    cpu.reg_write(x.UC_X86_REG_SI, destination)
    cpu.reg_write(x.UC_X86_REG_EFLAGS, 2)
    cpu.emu_start((CS << 4) + 0xb39b, (CS << 4) + 0xb3a5, count=1000)
    if cpu.reg_read(x.UC_X86_REG_IP) != 0xb3a5:
        raise SystemExit('Load copy did not reach its boundary')
    if bytes(cpu.mem_read((CS << 4) + offset, size)) != block:
        raise SystemExit(f'Load block mismatch at {words} words')
    print(f'PASS staged cursor for {words} words: save/load copied all {size} bytes')
print('LIMITS isolated copy only; journal capacity, cursor validity and natural gameplay are unverified')
