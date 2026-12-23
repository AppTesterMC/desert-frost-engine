#!/usr/bin/env python3
"""Exercise the original DOS map popup branch for four staged scene states."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--floppy-code', type=Path, required=True)
ap.add_argument('--cd-exe', type=Path, required=True)
ap.add_argument('--unicorn-dir', type=Path)
args = ap.parse_args()
if args.unicorn_dir:
    sys.path.insert(0, str(args.unicorn_dir))
import unicorn
from unicorn import x86_const as x


def sha(data):
    return hashlib.sha256(data).hexdigest()


floppy, cd_file = args.floppy_code.read_bytes(), args.cd_exe.read_bytes()
if sha(floppy) != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
    raise SystemExit('unexpected floppy code segment')
if sha(cd_file) != '5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9':
    raise SystemExit('unexpected CD executable')
if cd_file[:2] != b'MZ':
    raise SystemExit('CD executable is not MZ')
header = struct.unpack_from('<H', cd_file, 8)[0] * 16
cd = cd_file[header:header + 65536]
if len(floppy) != 65536 or len(cd) != 65536:
    raise SystemExit('code segment is incomplete')

for release, code, entry, offer, exit_, stub, worm_row in (
        ('floppy', floppy, 0x6d5c, 0x6da3, 0x6dae, 0x8c38, 0x274c),
        ('cd', cd, 0x5fbc, 0x6003, 0x600e, 0x7f27, 0x20e6)):
    for scene, room, ridden, expected in ((0xff, 0, 0x40, True), (0xff, 0, 0, False),
                                           (0x20, 8, 0x40, False), (0x01, 1, 0x40, False)):
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        cpu.mem_map(0x10000, 0x30000)
        cpu.mem_write(0x10000, code)
        cpu.mem_write(0x10000 + stub, b'\xc3')  # unrelated parked-ornithopter query
        cpu.mem_write(0x30000 + 8, bytes((scene, 0, ridden, room)))
        for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                           (x.UC_X86_REG_SS, 0x3000), (x.UC_X86_REG_SP, 0xf000)):
            cpu.reg_write(reg, value)
        reached = []

        def stop(uc, address, size, data):
            if address in (0x10000 + offer, 0x10000 + exit_):
                reached.append((address - 0x10000, uc.reg_read(x.UC_X86_REG_BP)))
                uc.emu_stop()

        cpu.hook_add(unicorn.UC_HOOK_CODE, stop)
        cpu.emu_start(0x10000 + entry, 0x20000, count=500)
        actual = bool(reached and reached[0] == (offer, worm_row))
        if not reached or actual != expected:
            raise SystemExit(f'FAIL {release}: scene={scene:#x} room={room} flag={ridden:#x} reached={reached}')
    print(f'PASS {release}: desert with ridden flag offers worm; three controls do not')
print('LIMITS: isolated native instruction branch, stubbed query; not a full map interaction')
