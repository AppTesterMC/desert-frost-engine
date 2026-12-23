#!/usr/bin/env python3
"""Compare a staged zero-enemy MASSIVE ATTACK with original DOS routines.

Original assets, an original-memory fixture and outputs from the private engine
probe are supplied separately. This does not establish a natural battle replay.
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
        ('floppy', floppy, 0x807b, 0x80ae, 0x80c3, 0x81a2, 0xdec1, args.floppy_output),
        ('cd', cd, 0x7317, 0x734a, 0x735f, 0x743e, 0xe3cc, args.cd_output),
    )
    for name, code, start, force_at, normal_exit, won_at, rng_at, output in cases:
        actual = [[int(v) for v in line.split()] for line in output.read_text().splitlines()]
        if len(actual) != 4 or any(len(row) != 6 for row in actual):
            raise SystemExit('FAIL ' + name + ': invalid engine output')
        for (job, population), row in zip(((4, 100), (4, 0), (6, 100), (6, 0)), actual):
            ds = bytearray(base)
            loc, troop = 0x100 + 2 * 28, 0x8aa
            ds[troop:troop + 27] = bytes(27)
            ds[troop], ds[troop + 3], ds[troop + 21], ds[troop + 23], ds[troop + 26] = 1, job, 50, 50, population
            struct.pack_into('<H', ds, troop + 4, loc)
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
                if ip == rng_at:
                    sp = uc.reg_read(x.UC_X86_REG_SP)
                    ret = struct.unpack('<H', uc.mem_read(0x30000 + sp, 2))[0]
                    uc.reg_write(x.UC_X86_REG_SP, sp + 2)
                    uc.reg_write(x.UC_X86_REG_AL, 0)
                    uc.reg_write(x.UC_X86_REG_IP, ret)
                elif ip == force_at:
                    forces.append(struct.unpack('<HH', bytes(uc.mem_read(0x30094, 4))))
                elif ip in (normal_exit, won_at):
                    stops.append(ip)
                    uc.emu_stop()

            cpu.hook_add(unicorn.UC_HOOK_CODE, hook)
            cpu.emu_start(0x10000 + start, 0, count=200000)
            if len(stops) != 1 or len(forces) != 1:
                raise SystemExit('FAIL ' + name + ': original did not reach expected checkpoint')
            status = bytes(cpu.mem_read(0x30000 + loc + 10, 1))[0]
            expected_stop = won_at if job == 6 else normal_exit
            if stops[0] != expected_stop or forces[0][0] != 0 or bool(forces[0][1]) != bool(population):
                raise SystemExit('FAIL ' + name + ': unexpected original control outcome')
            if (row[:2] != [job, population] or row[2] != int(job == 6)
                    or (row[4], row[5]) != forces[0] or row[3] != status):
                raise SystemExit(f'FAIL {name} job {job}, population {population}: original flag {status}, '
                                 f'forces {forces[0]}, engine {row}')
        print('PASS', name, 'fighting and training controls match the original first state change')
    print('Limits: constructed state; CD uses a floppy-derived memory fixture. '
          'Natural battles, complete post-state and other editions are not compared.')


if __name__ == '__main__':
    main()
