#!/usr/bin/env python3
"""Compare both full-width engine RNGs with supplied original DOS code."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

import unicorn
from unicorn import x86_const as x86

ROUTINES = {
    'floppy': (0xdeac, 0xfc48, ('0fe2125b96d776893702efe51e90e7592ae5c6f1226665da9920cb1b6e3d04fc',
                               '790c8c09caeceed67065378cf630b72a331f5b44315e3f1f240cd0289ee01b7c')),
    'cd': (0xe3b7, 0xd824, ('1f22b034e8fdce51631bf058b17703def5401db5c96a5128bd99a148f84ef98f',
                           '5dcdf3c1b0fe8b50463ad943f136346c84424df82ba6925279cd6b1b4219980c')),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--driver', required=True, type=Path)
    parser.add_argument('--native-memory', required=True, type=Path)
    parser.add_argument('--edition', required=True, choices=ROUTINES)
    parser.add_argument('--code-segment', type=lambda value: int(value, 0), default=0x170)
    parser.add_argument('--all-seeds', action='store_true')
    parser.add_argument('--compat-controls', action='store_true',
                        help='check that existing Amiga and Sega CD behavior is unchanged')
    args = parser.parse_args()
    native_ip, seed_offset, hashes = ROUTINES[args.edition]
    image = args.native_memory.read_bytes()
    start = args.code_segment * 16 + native_ip
    code = image[start:start + 40]
    if tuple(hashlib.sha256(part).hexdigest() for part in (code[:21], code[21:])) != hashes:
        parser.error('memory does not contain the expected original routines')
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_write(0x10000 + native_ip, code)
    cpu.mem_write(0x3f000, struct.pack('<H', 0xfff0))
    for reg, value in ((x86.UC_X86_REG_CS, 0x1000), (x86.UC_X86_REG_DS, 0x3000),
                       (x86.UC_X86_REG_SS, 0x3000)):
        cpu.reg_write(reg, value)
    failed = False
    for mode, offset, edge in (('masked', 0, 0x139b), ('raw', 21, 0x92cf)):
        rows = subprocess.check_output([str(args.driver.resolve(strict=True)), mode, 'dos'], text=True).splitlines()
        if len(rows) != 65536:
            raise ValueError(f'expected 65536 engine rows, got {len(rows)}')
        seeds = range(65536) if args.all_seeds else (edge,)
        mismatches = []
        for seed in seeds:
            cpu.mem_write(0x30000 + seed_offset + (2 if offset else 0), struct.pack('<H', seed))
            cpu.reg_write(x86.UC_X86_REG_SP, 0xf000)
            cpu.reg_write(x86.UC_X86_REG_BX, 0xffff)
            cpu.reg_write(x86.UC_X86_REG_EFLAGS, 2)
            cpu.emu_start(0x10000 + native_ip + offset, 0x1fff0, count=50)
            expected = (cpu.reg_read(x86.UC_X86_REG_AX),
                        struct.unpack('<H', cpu.mem_read(0x30000 + seed_offset + (2 if offset else 0), 2))[0])
            actual = tuple(int(value, 16) for value in rows[seed].split())
            if actual != expected:
                mismatches.append((seed, actual, expected))
        print(f'{args.edition} {mode}: {len(mismatches)} mismatches')
        for seed, actual, expected in mismatches[:3]:
            print(f'  seed {seed:04x}: engine={actual}, original={expected}')
        failed |= bool(mismatches)
        if args.compat_controls:
            for edition in ('amiga', 'segacd'):
                control = subprocess.check_output([str(args.driver.resolve()), mode, edition], text=True).splitlines()
                if len(control) != 65536:
                    raise ValueError(f'expected 65536 {edition} rows')
                multiplier = 0xe56d if mode == 'masked' else 0xcbd1
                bad = 0
                for seed, row in enumerate(control):
                    product = seed * multiplier + 1
                    expected = (((product >> 8) & 0xff) | (((product >> 16) & 0xff) << 8), product & 0xffff)
                    bad += tuple(int(value, 16) for value in row.split()) != expected
                print(f'{edition} {mode} existing behavior: {bad} mismatches')
                failed |= bool(bad)
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
