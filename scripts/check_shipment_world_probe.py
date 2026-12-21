#!/usr/bin/env python3
"""Compare instrumented engine output with staged original DOS instructions.

The original program and checkpoint are supplied by the user. This tests
isolated gate/debit/illness outcomes, not a naturally played campaign.
"""
import argparse
import hashlib
from pathlib import Path
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('floppy-code', 'cd-exe', 'native-ram', 'floppy-output', 'cd-output'):
        ap.add_argument('--' + arg, type=Path, required=True)
    ap.add_argument('--unicorn-dir', type=Path, help='optional directory containing the unicorn Python package')
    a = ap.parse_args()
    if a.unicorn_dir:
        sys.path.insert(0, str(a.unicorn_dir.resolve()))
    import unicorn
    from unicorn import x86_const as x
    pins = ((a.floppy_code, 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'),
            (a.cd_exe, '5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9'),
            (a.native_ram, '7018f573db716e09e3e1ed73af911d5c68f96fb3114fb938b1b6b73ea00e1d96'))
    for path, digest in pins:
        if sha(path) != digest:
            ap.error(f'unexpected original evidence hash: {path}')
    floppy = a.floppy_code.read_bytes()
    cd = a.cd_exe.read_bytes()
    cd = cd[16 * int.from_bytes(cd[8:10], 'little'):][:65536]
    raw = a.native_ram.read_bytes()

    def cpu(code):
        m = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        m.mem_map(0x10000, 0x50000); m.mem_write(0x10000, code); m.mem_write(0x30000, raw)
        for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                           (x.UC_X86_REG_ES, 0x3000), (x.UC_X86_REG_SS, 0x4000), (x.UC_X86_REG_SP, 0xf000)):
            m.reg_write(reg, value)
        return m

    def section(m, start, *stops):
        seen = []
        def hook(uc, address, size, data):
            if address - 0x10000 in stops:
                seen.append(address - 0x10000); uc.emu_stop()
        handle = m.hook_add(unicorn.UC_HOOK_CODE, hook)
        m.emu_start(0x10000 + start, 0x20000, count=200000); m.hook_del(handle)
        if len(seen) != 1:
            raise RuntimeError(f'original did not reach expected stop after {start:#x}: {seen}')
        return seen[0]

    def write(m, off, value, size=2):
        m.mem_write(0x30000 + off, value.to_bytes(size, 'little'))

    def read(m, off, size=2):
        return int.from_bytes(m.mem_read(0x30000 + off, size), 'little')

    outputs = {'floppy': [row.split() for row in a.floppy_output.read_text().splitlines()],
               'cd': [row.split() for row in a.cd_output.read_text().splitlines()]}
    for name, code, entry, send, skip, offset in (('floppy', floppy, 0x386a, 0x2878, 0x3883, 0x1156),
                                                   ('cd', cd, 0x35c8, 0x2566, 0x35e3, 0x1158)):
        rows = [row for row in outputs[name] if row[0] == 'gate']
        if len(rows) != 20:
            raise SystemExit(f'FAIL {name}: expected 20 engine gate rows')
        for row in rows:
            latch, agreed, present, engine = map(int, row[1:]); m = cpu(code)
            for off, value, size in ((0xb, 8, 1), (0xc0, agreed, 2), (0x12, present, 2), (offset, latch, 2)):
                write(m, off, value, size)
            original = int(section(m, entry, send, skip) == send)
            if engine != original:
                raise SystemExit(f'FAIL {name} gate: {row}, original={original}')
    m = cpu(floppy)
    for off, value, size in ((2, 96, 2), (0x2a, 0x5c, 1), (0xf8, 0, 1), (0xb, 8, 1),
                             (0x12, 8, 2), (0x9f, 1, 1), (0x1a, 1, 1), (0xb4, 54, 2),
                             (0xa0, 125, 2), (0xbc, 435, 2)):
        write(m, off, value, size)
    section(m, 0x1586, 0x1593); stamped = read(m, 0x1156); section(m, 0x2806, 0x2828)
    expected = [['accepted', stamped, read(m, 0x1156), read(m, 0x1158), read(m, 0xc0), 1]]
    m.reg_write(x.UC_X86_REG_AX, read(m, 0xc0)); section(m, 0x2878, 0x28e9)
    expected.append(['shipped', read(m, 0x1156), read(m, 0x1158), read(m, 0xa0), read(m, 0xc0)])
    for day, stop in ((8, 0x21df), (9, 0x21d3)):
        write(m, 2, day * 16); section(m, 0x2180, stop)
        expected.append(['sickness', day, read(m, 0x1156), read(m, 0xf8, 1), read(m, 0x11e8)])
    if [[str(v) for v in row] for row in expected] != [row for row in outputs['floppy'] if row[0] != 'gate']:
        raise SystemExit(f'FAIL floppy staged accept/debit/illness: native={expected}')
    m = cpu(cd); write(m, 0x1156, 9); write(m, 0x1158, 0)
    section(m, 0x2510, 0x2516); accepted = [read(m, 0x1156), read(m, 0x1158)]
    section(m, 0x25d7, 0x25dd); shipped = [read(m, 0x1156), read(m, 0x1158)]
    rows = {row[0]: list(map(int, row[1:])) for row in outputs['cd'] if row[0] != 'gate'}
    if rows['accepted'][1:3] != accepted or rows['shipped'][:2] != shipped or rows['shipped'][2:] != [71, 54]:
        raise SystemExit(f'FAIL CD accept/debit: native={accepted}, {shipped}; engine={rows}')
    print('PASS 20 native floppy + 20 native CD gates, staged deadline-9 illness and CD latch controls')


if __name__ == '__main__':
    main()
