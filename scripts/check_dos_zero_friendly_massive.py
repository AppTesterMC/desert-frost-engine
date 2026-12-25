#!/usr/bin/env python3
"""Compare a staged zero-friendly-force attack with the original DOS code.

Original assets and private engine-probe output are supplied separately.
The original stops immediately after capture, before battle-loss handling.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('floppy-code', 'cd-exe', 'native-ram', 'floppy-output', 'cd-output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--unicorn-dir', type=Path)
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir.resolve(strict=True)))
    import unicorn
    from unicorn import x86_const as x

    for path, digest in (
            (args.floppy_code, 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'),
            (args.cd_exe, '5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9'),
            (args.native_ram, '7018f573db716e09e3e1ed73af911d5c68f96fb3114fb938b1b6b73ea00e1d96')):
        if sha(path) != digest:
            parser.error('unexpected original input: ' + str(path))
    floppy = args.floppy_code.read_bytes()
    exe = args.cd_exe.read_bytes()
    cd = exe[16 * int.from_bytes(exe[8:10], 'little'):][:65536]
    base = args.native_ram.read_bytes()
    cases = (
        ('floppy', floppy, 0x807b, 0x80ae, 0x80c3, 0x82ab, 0xdec1, 0xdeac, 0x7d19, args.floppy_output),
        ('cd', cd, 0x7317, 0x734a, 0x735f, 0x7547, 0xe3cc, 0xe3b7, 0x6fb0, args.cd_output),
    )
    for name, code, start, force_at, normal_exit, captured_at, rng_at, masked_at, message_at, output in cases:
        actual = [[int(v) for v in line.split()] for line in output.read_text().splitlines()]
        if len(actual) != 2 or any(len(row) != 8 for row in actual):
            raise SystemExit('FAIL ' + name + ': invalid engine output')
        for job, row in zip((4, 6), actual):
            ds = bytearray(base)
            loc, first = 0x100 + 2 * 28, 0x8aa
            second = first + 27
            ds[first:second + 27] = bytes(54)
            ds[first], ds[first + 1], ds[first + 3] = 1, 2, job
            ds[first + 21], ds[first + 23] = 50, 50
            ds[second], ds[second + 3], ds[second + 0x10] = 2, 4, 0x80
            ds[second + 21], ds[second + 23], ds[second + 26] = 50, 50, 100
            struct.pack_into('<H', ds, first + 4, loc)
            struct.pack_into('<H', ds, second + 4, loc)
            ds[loc + 8], ds[loc + 9], ds[loc + 10] = 3, 1, 2
            struct.pack_into('<H', ds, 0x114e, loc)
            ds[7], ds[8] = 3, 3
            cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
            cpu.mem_map(0x10000, 0x30000)
            cpu.mem_write(0x10000, code)
            cpu.mem_write(0x30000, bytes(ds))
            for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                               (x.UC_X86_REG_ES, 0x3000), (x.UC_X86_REG_SS, 0x3000),
                               (x.UC_X86_REG_SP, 0xf000)):
                cpu.reg_write(reg, value)
            stops, forces = [], []

            def hook(uc, address, size, user):
                ip = address - 0x10000
                if ip in (rng_at, masked_at, message_at):
                    sp = uc.reg_read(x.UC_X86_REG_SP)
                    ret = struct.unpack('<H', uc.mem_read(0x30000 + sp, 2))[0]
                    uc.reg_write(x.UC_X86_REG_SP, sp + 2)
                    if ip == rng_at:
                        uc.reg_write(x.UC_X86_REG_AL, 255)
                    elif ip == masked_at:
                        uc.reg_write(x.UC_X86_REG_AL, 0)
                    uc.reg_write(x.UC_X86_REG_IP, ret)
                elif ip == force_at:
                    forces.append(struct.unpack('<HH', bytes(uc.mem_read(0x30094, 4))))
                elif ip in (normal_exit, captured_at):
                    stops.append(ip)
                    uc.emu_stop()

            cpu.hook_add(unicorn.UC_HOOK_CODE, hook)
            cpu.emu_start(0x10000 + start, 0, count=200000)
            if len(stops) != 1 or len(forces) != 1:
                raise SystemExit('FAIL ' + name + ': original did not reach expected checkpoint')
            expected_stop = captured_at if job == 6 else normal_exit
            troop = bytes(cpu.mem_read(0x30000 + first, 27))
            status = bytes(cpu.mem_read(0x30000 + loc + 10, 1))[0]
            if stops[0] != expected_stop or forces[0][0] == 0 or forces[0][1] != 0:
                raise SystemExit('FAIL ' + name + ': unexpected original control outcome')
            # A fighting troop's engine status is read after the complete
            # attack, but the original stops before battle-loss handling.
            if (row[0] != job or row[1] != 0 or (row[3], row[4]) != forces[0]
                    or row[5:] != [troop[3], troop[26], troop[25]]
                    or (job == 4 and row[2] != status)):
                raise SystemExit(f'FAIL {name} job {job}: original troop '
                                 f'{[troop[3], troop[26], troop[25]]}, forces {forces[0]}, engine {row}')
        print('PASS', name, 'zero-friendly-force capture and training controls')
    print('Limits: constructed floppy-derived state; RNG and message callback stubbed in the original. '
          'Natural play and post-capture consequences were not compared.')


if __name__ == '__main__':
    main()
