#!/usr/bin/env python3
"""Compare engine shipment RNG against a captured original DOS routine.

Requires Unicorn, a full original memory capture, and the separately built
test driver. It does not modify game saves. See FINDINGS.md for build steps.
"""
import argparse
import hashlib
import itertools
from pathlib import Path
import struct
import subprocess
import sys

import unicorn
from unicorn import x86_const as x86


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--driver', type=Path, required=True)
    parser.add_argument('--native-memory', type=Path, required=True)
    parser.add_argument('--demand-driver', type=Path)
    parser.add_argument('--code-segment', type=lambda s: int(s, 0), default=0x170)
    parser.add_argument('--edition', choices=('floppy', 'cd'), default='floppy')
    parser.add_argument('--compat-controls', action='store_true')
    args = parser.parse_args()
    if args.demand_driver and args.edition != 'floppy':
        parser.error('the demand control currently supports floppy only')
    memory = args.native_memory.read_bytes()
    native_ip, seed_offset, routine_hash = (
        (0xdeac, 0xfc48, '0fe2125b96d776893702efe51e90e7592ae5c6f1226665da9920cb1b6e3d04fc')
        if args.edition == 'floppy' else
        (0xe3b7, 0xd824, '1f22b034e8fdce51631bf058b17703def5401db5c96a5128bd99a148f84ef98f'))
    start = args.code_segment * 16 + native_ip
    routine = memory[start:start + 0x15]
    if hashlib.sha256(routine).hexdigest() != routine_hash:
        parser.error('memory does not contain the expected original RNG routine')
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_write(0x10000 + native_ip, routine)
    cpu.mem_write(0x3f000, struct.pack('<H', 0xfff0))
    for reg, value in ((x86.UC_X86_REG_CS, 0x1000), (x86.UC_X86_REG_DS, 0x3000),
                       (x86.UC_X86_REG_SS, 0x3000)):
        cpu.reg_write(reg, value)
    driver = str(args.driver.resolve(strict=True))
    rows = subprocess.check_output([driver], text=True).splitlines()
    if len(rows) != 65536:
        raise ValueError(f'expected 65536 engine rows, got {len(rows)}')
    mismatches = [0, 0, 0]
    for seed, row in enumerate(rows):
        actual = tuple(int(value, 16) for value in row.split())
        cpu.mem_write(0x30000 + seed_offset, struct.pack('<H', seed))
        cpu.mem_write(0x30000, struct.pack('<H', seed))
        cpu.reg_write(x86.UC_X86_REG_SP, 0xf000)
        cpu.reg_write(x86.UC_X86_REG_BX, 0x3f)
        cpu.reg_write(x86.UC_X86_REG_EFLAGS, 2)
        cpu.emu_start(0x10000 + native_ip, 0x1fff0, count=50)
        expected = (cpu.reg_read(x86.UC_X86_REG_AX),
                    struct.unpack('<H', cpu.mem_read(0x30000 + seed_offset, 2))[0],
                    struct.unpack('<H', cpu.mem_read(0x30000, 2))[0])
        if len(actual) != 3:
            raise ValueError(f'malformed engine row for seed {seed}')
        for i in range(3):
            mismatches[i] += actual[i] != expected[i]
    print(f'{args.edition}: 65536 seeds; mismatches for output, RNG seed, game word: {mismatches}')
    if any(mismatches):
        return 1
    if args.compat_controls:
        for edition in ('amiga', 'segacd'):
            control = subprocess.check_output([driver, edition], text=True).splitlines()
            if len(control) != 65536:
                raise ValueError(f'expected 65536 {edition} rows')
            failures = 0
            for seed, row in enumerate(control):
                word = seed or 0xace1
                word = ((word >> 1) ^ (0xb400 if word & 1 else 0)) & 0xffff
                failures += tuple(int(value, 16) for value in row.split()) != (word & 0x3f, seed, word)
            print(f'{edition} existing fallback: 65536 seeds; mismatches: {failures}')
            if failures:
                return 1
    if args.demand_driver:
        demand = memory[args.code_segment * 16 + 0x23ea:args.code_segment * 16 + 0x2430]
        if hashlib.sha256(demand).hexdigest() != '21df42506699037207205ce001e87dfcdecff564d306024f11a583314f473df2':
            parser.error('memory does not contain the expected floppy demand calculation')
        cpu.mem_write(0x123ea, demand)
        cases = list(itertools.product([0, 1, 0x1234, 0x95da, 0xffff],
                                       [0, 1, 8, 30, 255], [0, 1, 64, 127, 128, 255]))
        rows = subprocess.check_output([str(args.demand_driver.resolve(strict=True))],
                                       input=''.join(f'{a} {b} {c}\n' for a, b, c in cases),
                                       text=True).splitlines()
        if len(rows) != len(cases):
            raise ValueError(f'expected {len(cases)} demand rows')
        bad = 0
        for (seed, count, fulfilment), row in zip(cases, rows):
            cpu.mem_write(0x3fc48, struct.pack('<H', seed))
            cpu.mem_write(0x30000, struct.pack('<H', 0x1234))
            cpu.mem_write(0x300be, bytes([fulfilment, 0x80]))
            cpu.mem_write(0x300c3, bytes([count]))
            # At the due-day branch AX is day minus deadline, which is zero.
            cpu.reg_write(x86.UC_X86_REG_AX, 0)
            cpu.reg_write(x86.UC_X86_REG_SP, 0xf000)
            cpu.reg_write(x86.UC_X86_REG_EFLAGS, 2)
            cpu.emu_start(0x123ea, 0x12430, count=200)
            expected = (struct.unpack('<H', cpu.mem_read(0x300bc, 2))[0],
                        cpu.mem_read(0x300c3, 1)[0],
                        struct.unpack('<H', cpu.mem_read(0x3fc48, 2))[0],
                        struct.unpack('<H', cpu.mem_read(0x30000, 2))[0])
            bad += tuple(map(int, row.split())) != expected
        print(f'floppy demand: {len(cases)} constructed cases; mismatches: {bad}')
        if bad:
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
