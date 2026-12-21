#!/usr/bin/env python3
"""Compare a constructed floppy restock call with a linked engine driver.

Supply the original floppy code segment separately; no game code is shipped.
This compares one subroutine, not a naturally played day or full campaign.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import sys

STATE_SIZE = 0x1500
ROUTINES = (
    (0x1FE9, 0x201D, '5a7e6ccacd7a4d9e0143702ce9283fb6c0317dc999d05900cc92ffc4da9e1ca9'),
    (0xDEC1, 0xDED4, '790c8c09caeceed67065378cf630b72a331f5b44315e3f1f240cd0289ee01b7c'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--floppy-code', type=Path, required=True, help='captured 64 KiB original code segment')
    parser.add_argument('--driver', type=Path, required=True, help='linked dos-smuggler-restock-driver')
    parser.add_argument('--unicorn-dir', type=Path, help='optional directory containing the Unicorn Python package')
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir.resolve(strict=True)))
    import unicorn
    from unicorn import x86_const as x86

    code = args.floppy_code.read_bytes()
    if len(code) != 0x10000 or any(hashlib.sha256(code[a:b]).hexdigest() != h for a, b, h in ROUTINES):
        parser.error('expected original 64 KiB code segment with matching restock and RNG routines')
    failed = False
    for seed in (0x1234, 0, 0xffff):
        for mode in ('eligible', 'ineligible', 'mixed'):
            data = bytearray(0x10000)
            struct.pack_into('<H', data, 0, 0x5678)
            struct.pack_into('<H', data, 0xfc4a, seed)
            for i in range(2):
                p = 0x10d8 + i * 17
                data[p] = i + 1
                data[p + 2] = 8 if mode == 'eligible' or (mode == 'mixed' and i == 0) else 0
                data[p + 4:p + 9] = bytes((0, 2, 0, 0, 0))
                data[p + 9:p + 14] = bytes((128, 128, 0, 128, 128))
            data[0x10d8 + 34] = 0x14

            cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
            cpu.mem_map(0x10000, 0x30000)
            cpu.mem_write(0x10000, code)
            cpu.mem_write(0x30000, bytes(data))
            cpu.mem_write(0x3f000, struct.pack('<H', 0xfff0))
            for register, value in ((x86.UC_X86_REG_CS, 0x1000), (x86.UC_X86_REG_DS, 0x3000),
                                    (x86.UC_X86_REG_SS, 0x3000), (x86.UC_X86_REG_SP, 0xf000),
                                    (x86.UC_X86_REG_EFLAGS, 2)):
                cpu.reg_write(register, value)
            cpu.emu_start(0x11fe9, 0x1fff0, count=1000)
            if cpu.reg_read(x86.UC_X86_REG_IP) != 0xfff0:
                raise RuntimeError('original restock did not return')
            original = bytes(cpu.mem_read(0x30000, STATE_SIZE))
            original_seed = struct.unpack('<H', cpu.mem_read(0x3fc4a, 2))[0]
            result = subprocess.check_output([str(args.driver.resolve(strict=True))],
                                             input=bytes(data[:STATE_SIZE]) + struct.pack('<H', seed))
            if len(result) != STATE_SIZE + 2:
                raise ValueError('unexpected engine driver output size')
            engine, engine_seed = result[:STATE_SIZE], struct.unpack('<H', result[STATE_SIZE:])[0]
            differences = [i for i in range(STATE_SIZE) if original[i] != engine[i]]
            failed |= bool(differences) or original_seed != engine_seed
            print(f'{seed:04x} {mode}: {len(differences)} DS differences; '
                  f'original seed {original_seed:04x}, engine seed {engine_seed:04x}')
            if differences:
                print('  differing offsets:', ', '.join(f'{i:04x}' for i in differences))
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
