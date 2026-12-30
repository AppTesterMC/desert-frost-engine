#!/usr/bin/env python3
"""Check floppy MOVE TROOP dispatch using an authorized native code segment.

This intercepts the dispatch's callees and checks only whether staging is
called and which reaction context is passed; it is not a full-game replay.
The caller supplies the original code and a captured data segment locally.
"""
import argparse
import hashlib
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_CS, UC_X86_REG_DI,
                               UC_X86_REG_DS, UC_X86_REG_IP, UC_X86_REG_SI,
                               UC_X86_REG_SP, UC_X86_REG_SS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--floppy-code', type=Path, required=True)
    parser.add_argument('--data-segment', type=Path, required=True)
    args = parser.parse_args()
    code = args.floppy_code.read_bytes()
    if hashlib.sha256(code).hexdigest() != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
        parser.error('unrecognized floppy code segment')
    data = args.data_segment.read_bytes()
    if len(data) < 0x900 or len(data) > 65536:
        parser.error('data segment must contain the troop records and fit in 64 KiB')

    cases = [('ordinary-same', 0x8aa, True, 0, 0x10),
             ('ordinary-other', 0x8aa, False, 1, 0x0b),
             ('prospector-same', 0x8e0, True, 1, 0x0b)]
    for name, troop, same, expected_stages, expected_context in cases:
        cpu = Uc(UC_ARCH_X86, UC_MODE_16)
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(0x10000, code)
        cpu.mem_write(0x20000, data)
        cpu.reg_write(UC_X86_REG_CS, 0x1000)
        cpu.reg_write(UC_X86_REG_DS, 0x2000)
        cpu.reg_write(UC_X86_REG_SS, 0x3000)
        cpu.reg_write(UC_X86_REG_SP, 0xff00)
        cpu.reg_write(UC_X86_REG_SI, troop)
        location = struct.unpack('<H', cpu.mem_read(0x20000 + troop + 4, 2))[0]
        cpu.reg_write(UC_X86_REG_DI, location if same else (location + 28) & 0xffff)
        observed = {'stages': 0, 'context': None, 'finished': False}

        def hook(machine, address, size, user_data):
            offset = address - 0x10000
            if offset == 0xa9c3:
                observed['finished'] = True
                machine.emu_stop()
            elif offset in (0x349a, 0x3144, 0xa792, 0xa9a5, 0x88d9):
                if offset == 0x349a:
                    observed['stages'] += 1
                if offset == 0xa792:
                    observed['context'] = machine.reg_read(UC_X86_REG_AX) & 255
                sp = machine.reg_read(UC_X86_REG_SP)
                ret = struct.unpack('<H', machine.mem_read(0x30000 + sp, 2))[0]
                machine.reg_write(UC_X86_REG_SP, (sp + 2) & 0xffff)
                machine.reg_write(UC_X86_REG_IP, ret)

        cpu.hook_add(UC_HOOK_CODE, hook)
        cpu.emu_start(0x18fd6, 0x20000, count=1000)
        expected = {'stages': expected_stages, 'context': expected_context, 'finished': True}
        if observed != expected:
            raise SystemExit(f'FAIL {name}: observed {observed}, expected {expected}')
        print(f'PASS {name}: {expected_stages} staging call(s), context {expected_context:#x}')


if __name__ == '__main__':
    main()
