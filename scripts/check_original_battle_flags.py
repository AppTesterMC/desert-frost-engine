#!/usr/bin/env python3
"""Compare four staged battle-force cases against the original DOS routines.

Original assets and probe outputs must be supplied locally. This is an
isolated state comparison, not a played campaign or an end-to-end battle.
Engine output provenance must be checked separately against probe manifests.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path, edition):
    result = []
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f'{path}: expected five integers per row')
        values = list(map(int, parts))
        # The fifth field is the floppy condition-296 predicate. Its ID is
        # edition-specific and is intentionally ignored in the CD case.
        result.append(values if edition == 'floppy' else values[:4])
    if len(result) != 4:
        raise ValueError(f'{path}: expected exactly four staged cases')
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('floppy-code', 'cd-exe', 'native-ram', 'floppy-condit', 'floppy-output', 'cd-output'):
        ap.add_argument('--' + name, type=Path, required=True)
    ap.add_argument('--unicorn-dir', type=Path, help='optional directory containing the unicorn Python package')
    a = ap.parse_args()
    if a.unicorn_dir:
        sys.path.insert(0, str(a.unicorn_dir.resolve()))
    import unicorn
    from unicorn import x86_const as x
    pins = ((a.floppy_code, 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'),
            (a.cd_exe, '5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9'),
            (a.native_ram, '7018f573db716e09e3e1ed73af911d5c68f96fb3114fb938b1b6b73ea00e1d96'),
            (a.floppy_condit, '787d671866fcf9d1b8711698b4323ac66142ff69bf31ece7c66fde1c3ca0c190'))
    for path, digest in pins:
        if sha(path) != digest:
            ap.error(f'unexpected evidence hash: {path}')
    table = a.floppy_condit.read_bytes()
    if table[5194:5201] != bytes.fromhex('02 5e 10 81 00 04 ff'):
        ap.error('floppy condition 296 bytes differ from the decoded bit-test')
    floppy, exe, base = a.floppy_code.read_bytes(), a.cd_exe.read_bytes(), a.native_ram.read_bytes()
    cd = exe[16 * int.from_bytes(exe[8:10], 'little'):][:65536]
    for name, code, start, stop, output in (('floppy', floppy, 0x366a, 0x3684, a.floppy_output),
                                             ('cd', cd, 0x33be, 0x33d8, a.cd_output)):
        expected = []
        for speech in (0, 0x400):
            for stale in (0, 0x400):
                ds = bytearray(base)
                loc, troop = 0x100 + 2 * 28, 0x8aa
                ds[troop:troop + 27] = bytes(27)
                ds[troop], ds[troop + 3], ds[troop + 21], ds[troop + 23], ds[troop + 26] = 1, 4, 50, 50, 100
                struct.pack_into('<H', ds, troop + 4, loc)
                struct.pack_into('<H', ds, troop + 0x12, speech)
                ds[loc + 9] = 1
                struct.pack_into('<H', ds, 0x5c, 0)
                struct.pack_into('<H', ds, 0x5e, stale)
                u = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
                u.mem_map(0x10000, 0x30000)
                u.mem_write(0x10000, code)
                u.mem_write(0x30000, bytes(ds))
                for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                                   (x.UC_X86_REG_ES, 0x3000), (x.UC_X86_REG_SS, 0x3000),
                                   (x.UC_X86_REG_SP, 0xf000), (x.UC_X86_REG_DI, loc)):
                    u.reg_write(reg, value)
                u.emu_start(0x10000 + start, 0x10000 + stop, count=200000)
                if u.reg_read(x.UC_X86_REG_IP) != stop:
                    raise RuntimeError(f'{name}: original routine did not reach return')
                bits10, bits12 = struct.unpack('<HH', bytes(u.mem_read(0x3005c, 4)))
                row = [speech, stale, bits10, bits12]
                if name == 'floppy':
                    row.append(int(bool(bits12 & 0x400)))
                expected.append(row)
        actual = rows(output, name)
        if actual != expected:
            raise SystemExit(f'FAIL {name}: original={expected}, engine={actual}')
    print('PASS four staged original floppy and four CD force-flag comparisons; '
          'condition 296 checked only for floppy')


if __name__ == '__main__':
    main()
