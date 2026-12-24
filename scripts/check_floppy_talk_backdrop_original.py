#!/usr/bin/env python3
"""Run the original DOS floppy's talk backdrop and talk close routines by themselves.

CS:3d68 draws what is behind a speaker's portrait. It is executed in a CPU
emulator for a speaker who stands in the room, again once the view is zoomed,
for a speaker without a marker and in a battle. The room draw and the two
buffer routines it calls return at once; which of them it calls, with what,
and ds:42fb afterwards are reported. CS:a278, the talk menu's close callback,
is then run to see where ds:42fb bit 7 is cleared.

This is the original's code run on a made-up data segment, not the game:
nothing is drawn and no talk is replayed. The code segment and the emulator
are supplied by the user and are not part of the repository.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
CODE_SEGMENT = 0x1000
DATA_SEGMENT = CODE_SEGMENT + 0xecf   # the program's data group; its stack lives there too
STUB_SEGMENT = 0x8000                 # far returns that stand for the video driver
RETURN = 0xfffe
# The buffer segments kept at ds:fe09, ds:fe0d and ds:fe11.
FE09, FE0D, FE11 = 0xa000, 0x5000, 0x6000
VIEW = (0, 0, 320, 152)               # the view's rectangle, ds:147d
ZOOM, COPY = 0, 1                     # offsets in STUB_SEGMENT
ROOM_DRAW = 0x3a74

SPEAKER, ANCHOR, NO_ANCHOR = 0, (100, 60), (0xffff, 0xffff)
ROOM = ('room draw', 0x80)            # with ds:42fb bit 7 set: nobody is drawn
ZOOMED = ('zoom', FE0D, FE11, ANCHOR, 6)
SHOWN = ('copy', FE11, FE09, VIEW)

# case, ds:2b (battle), ds:42fb before, anchor, calls, ds:42fb after
BACKDROP = (
    ('a speaker in the room', 0, 0x00, ANCHOR, [ROOM, ZOOMED, SHOWN], 0x80),
    ('the view is zoomed already', 0, 0x80, ANCHOR, [], 0x80),
    ('a speaker without a marker', 0, 0x00, NO_ANCHOR, [], 0x00),
    ('in a battle', 1, 0x00, ANCHOR, [SHOWN], 0x00),
)

# case, ds:11d6 (travel), the speaker's flags (0x40: follows), ds:42fb after, from 0x80
CLOSE = (
    ('a speaker who stays', 0, 0x00, 0x00),
    ('a speaker who now follows', 0, 0x40, 0x00),
    ('while travelling', 1, 0x00, 0x80),
)
# Callees of the close callback that are not part of the question.
CLOSE_STUBS = (0x9875, 0xa112, 0xa130, 0xa537, 0x31a2, 0x3334, 0x3a71, 0xbf8d,
               0xbfdb, 0xc309, 0xc3c9, 0x329f, 0x5473)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--floppy-code', type=Path, required=True, help='the 64 KiB code segment of the original')
    parser.add_argument('--unicorn-dir', type=Path)
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    import unicorn
    from unicorn import x86_const as x

    code = args.floppy_code.read_bytes()
    if len(code) != 65536 or hashlib.sha256(code).hexdigest() != CODE_SHA256:
        raise SystemExit('unexpected floppy code segment')

    def machine(stubs):
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(CODE_SEGMENT << 4, code)
        for callee in stubs:
            cpu.mem_write((CODE_SEGMENT << 4) + callee, b'\xc3')
        cpu.mem_write(STUB_SEGMENT << 4, b'\xcb\xcb')
        for register, value in ((x.UC_X86_REG_CS, CODE_SEGMENT), (x.UC_X86_REG_DS, DATA_SEGMENT),
                                (x.UC_X86_REG_ES, DATA_SEGMENT), (x.UC_X86_REG_SS, DATA_SEGMENT),
                                (x.UC_X86_REG_SP, 0xffee)):
            cpu.reg_write(register, value)
        write(cpu, 0xffee, struct.pack('<H', RETURN))
        return cpu

    def write(cpu, offset, values):
        cpu.mem_write((DATA_SEGMENT << 4) + offset, bytes(values))

    def read(cpu, offset, size):
        return bytes(cpu.mem_read((DATA_SEGMENT << 4) + offset, size))

    def run(cpu, name, start):
        cpu.emu_start((CODE_SEGMENT << 4) + start, (CODE_SEGMENT << 4) + RETURN, count=10000)
        if cpu.reg_read(x.UC_X86_REG_IP) != RETURN:
            raise SystemExit(f'{name}: the routine did not return')

    failed = 0

    def report(name, got, expected):
        nonlocal failed
        if got == expected:
            print(f'PASS {name}: {got}')
        else:
            failed += 1
            print(f'FAIL {name}: {got}, expected {expected}', file=sys.stderr)

    for name, battle, flags, anchor, calls, after in BACKDROP:
        cpu = machine((ROOM_DRAW,))
        write(cpu, 0x2b, (battle,))
        write(cpu, 0x42fb, (flags,))
        write(cpu, 0x431b, struct.pack('<H', SPEAKER))
        write(cpu, 0x4339 + 4 * SPEAKER, struct.pack('<HH', *anchor))
        write(cpu, 0x147d, struct.pack('<4H', *VIEW))
        for offset, segment in ((0xfe09, FE09), (0xfe0d, FE0D), (0xfe11, FE11)):
            write(cpu, offset, struct.pack('<H', segment))
        write(cpu, 0x34c9, struct.pack('<HH', ZOOM, STUB_SEGMENT))
        write(cpu, 0x346d, struct.pack('<HH', COPY, STUB_SEGMENT))
        got = []

        def called(uc, address, size, user):
            register = uc.reg_read
            ds, es = register(x.UC_X86_REG_DS), register(x.UC_X86_REG_ES)
            dx, bx = register(x.UC_X86_REG_DX), register(x.UC_X86_REG_BX)
            bp, ax = register(x.UC_X86_REG_BP), register(x.UC_X86_REG_AX)
            if address == (CODE_SEGMENT << 4) + ROOM_DRAW:
                got.append(('room draw', read(uc, 0x42fb, 1)[0]))
            elif address == (STUB_SEGMENT << 4) + ZOOM:
                got.append(('zoom', ds, es, (dx, bx), bp))
            else:
                # CS:c33d passes the width in bp and the height in ax.
                got.append(('copy', ds, es, (dx, bx, dx + bp, bx + ax)))

        cpu.hook_add(unicorn.UC_HOOK_CODE, called, begin=(CODE_SEGMENT << 4) + ROOM_DRAW,
                     end=(CODE_SEGMENT << 4) + ROOM_DRAW)
        cpu.hook_add(unicorn.UC_HOOK_CODE, called, begin=STUB_SEGMENT << 4, end=(STUB_SEGMENT << 4) + 1)
        run(cpu, name, 0x3d68)
        report(name, (got, read(cpu, 0x42fb, 1)[0]), (calls, after))

    for name, travel, flags, after in CLOSE:
        cpu = machine(CLOSE_STUBS)
        record = 0xfd8 + 16 * SPEAKER
        write(cpu, 0x431b, struct.pack('<H', SPEAKER))
        write(cpu, 0x42f9, struct.pack('<H', record))
        write(cpu, record + 15, (flags,))
        write(cpu, 0x11d6, (travel,))
        write(cpu, 0x42fb, (0x80,))
        write(cpu, 0x23, (0,))
        run(cpu, name, 0xa278)
        report(f'talk closed, {name}', read(cpu, 0x42fb, 1)[0], after)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
