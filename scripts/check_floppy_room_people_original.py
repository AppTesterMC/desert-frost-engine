#!/usr/bin/env python3
"""Run the original DOS floppy room-people builder on the saves of the room checks.

The builder (CS:3334, with its troop classifier CS:33cb-3499) is executed by
itself in a CPU emulator over the data segment kept in a save, with Paul put
in one room of one place. The rows it writes, its chief slots, its Fremen and
its captain are compared with what check_floppy_room_people.py expects of
the engine for the same save and the same staging patch.

The arrival cases go on in the same emulator: the lookup GIVE ORDERS uses
(CS:768f-7698, ds:42b4[ds:42c8]), then the routine for the arrival of a troop
(CS:9053) for a troop due at the fortress, the lookup again, the builder
again and the lookup once more. ds:2840 names the menu that is up, the talk's
or the room's, which the arrival reads before it flags a redraw (ds:4297).

These are the original's routines run on a data segment, not the game: three
callees of the builder that only draw, stage the village's smugglers or stage
the place for the conditions return at once, and no click, talk, redraw or
clock is exercised. The code segment, the saves and the emulator are supplied
by the user and are not part of the repository.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

import check_floppy_room_people as room_checks
import dune_save_patch

CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
VILLAGE_SHA256 = room_checks.CASES['village']['sha256']
CODE_SEGMENT = 0x1000
DATA_SEGMENT = CODE_SEGMENT + 0xecf   # the program's data group; its stack lives there too
SAVED_DATA = 4718                     # bytes of the data segment kept in a save
RETURN = 0xfffe

# COMMAND1 ids of the rows: 0x7a the captain, 0x7b the smuggler, 0x7c the
# Fremen, 0x7d-0x84 the chiefs, 0x85 the prospectors' chief, 0x76 Harah.
CAPTAIN, SMUGGLER, FREMEN, CHIEF, PROSPECTOR, HARAH = 0x7a, 0x7b, 0x7c, 0x7d, 0x85, 0x76

# case, save, staging patch, place, room, rows, chief slots, Fremen, captain
RUNS = (
    ('held-fort room 2', 'fort', (), 3, 2, (CHIEF, CHIEF + 1), (1, 15), 0, 0),
    ('held-fort room 3', 'fort', (), 3, 3, (FREMEN, CHIEF), (2,), 30, 0),
    ('captain', 'fort', room_checks.CAPTAIN_PATCH, 3, 3, (CAPTAIN, FREMEN, CHIEF), (2,), 30, 31),
    ('captain-record', 'fort', room_checks.CASES['captain-record']['patch'], 3, 3,
     (CAPTAIN, FREMEN, CHIEF), (2,), 30, 31),
    ('chiefs-eight', 'fort', room_checks.EIGHT_CHIEFS_PATCH, 3, 2,
     (CHIEF, CHIEF + 1, CHIEF + 2, CHIEF + 3, PROSPECTOR, CHIEF + 5, CHIEF + 6, CHIEF + 7),
     (1, 15, 14, 17, 3, 16, 12, 9), 0, 0),
    # The ninth hired troop (26) took the first slot again; the count is 1.
    ('chiefs-nine', 'fort', room_checks.NINE_CHIEFS_PATCH, 3, 2, (CHIEF,), (26,), 0, 0),
    ('village', 'village', (), 20, 1, (SMUGGLER, HARAH), (), 0, 0),
)
# The room menu of the arrival cases' staging: ds:2598 the room's rows,
# ds:2608 the talk menu. ds:2840 points at the word naming the one that is up.
ROOM_MENU, TALK_MENU = 0x2598, 0x2608
MENU_STACK = 0x282a
# Troop 26, the ninth hired troop once it has arrived, and the fortress.
ARRIVING, FORT_PLACE = 26, 3


def data_segment(path, expected_sha256, patch):
    packed = path.read_bytes()
    if hashlib.sha256(packed).hexdigest() != expected_sha256:
        raise SystemExit(f'{path} is not the save these cases were read from')
    body = bytearray(dune_save_patch.unpack(packed))
    base = len(body) - SAVED_DATA
    for offset, values in patch:
        body[base + offset:base + offset + len(values)] = bytes(values)
    return bytes(body[base:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--floppy-code', type=Path, required=True, help='the 64 KiB code segment of the original')
    parser.add_argument('--fort-save', type=Path, required=True, help='the held-fortress DUNE21S1.SAV')
    parser.add_argument('--village-save', type=Path, required=True, help="the smugglers' village DUNE21S1.SAV")
    parser.add_argument('--unicorn-dir', type=Path)
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    import unicorn
    from unicorn import x86_const as x

    code = args.floppy_code.read_bytes()
    if len(code) != 65536 or hashlib.sha256(code).hexdigest() != CODE_SHA256:
        raise SystemExit('unexpected floppy code segment')
    saves = {'fort': (args.fort_save, room_checks.FORT), 'village': (args.village_save, VILLAGE_SHA256)}

    def machine(save, patch, place, room):
        """The builder's run for Paul in this room, and the means to go on from there."""
        data = data_segment(saves[save][0], saves[save][1], patch)
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(CODE_SEGMENT << 4, code)
        cpu.mem_write(DATA_SEGMENT << 4, data)
        # Drawing reset, smuggler staging and place staging: return at once.
        for callee in (0xa37a, 0x2630, 0x35ca):
            cpu.mem_write((CODE_SEGMENT << 4) + callee, b'\xc3')

        def write(offset, values):
            cpu.mem_write((DATA_SEGMENT << 4) + offset, bytes(values))

        def read(offset, size):
            return bytes(cpu.mem_read((DATA_SEGMENT << 4) + offset, size))

        def word(offset):
            return struct.unpack('<H', read(offset, 2))[0]

        def troop(pointer):
            return (pointer - 0x8aa) // 27 + 1 if pointer >= 0x8aa else 0

        def call(entry, stop=RETURN, **registers):
            for register, value in ((x.UC_X86_REG_CS, CODE_SEGMENT), (x.UC_X86_REG_DS, DATA_SEGMENT),
                                    (x.UC_X86_REG_ES, DATA_SEGMENT), (x.UC_X86_REG_SS, DATA_SEGMENT),
                                    (x.UC_X86_REG_SP, 0xffee)):
                cpu.reg_write(register, value)
            for name, value in registers.items():
                cpu.reg_write(getattr(x, 'UC_X86_REG_' + name.upper()), value)
            write(0xffee, struct.pack('<H', RETURN))
            cpu.emu_start((CODE_SEGMENT << 4) + entry, (CODE_SEGMENT << 4) + stop, count=200000)
            if cpu.reg_read(x.UC_X86_REG_IP) != stop:
                raise SystemExit(f'the routine at {entry:04x} did not reach {stop:04x}')

        def build():
            # The room rows as CS:31a2 leaves them: first page, one row, the end.
            write(0x2598, b'\xff\x00' + struct.pack('<HHH', 1, 0, 0))
            write(0x25a0, bytes(120))
            call(0x3334)
            got_rows = []
            offset = 0x259e
            while len(got_rows) <= 40:
                row = word(offset)
                if not row:
                    break
                got_rows.append(row & 0x3fff)
                offset += 4
            count = read(0x42c6, 1)[0]
            return (tuple(got_rows), tuple(troop(word(0x42b4 + 2 * k)) for k in range(count)),
                    troop(word(0x42b2)), troop(word(0x42c4)))

        def lookup():
            """CS:768f-7698: the troop record of the chief spoken to, ds:42b4[ds:42c8]."""
            call(0x768f, stop=0x769c)
            return troop(cpu.reg_read(x.UC_X86_REG_SI))

        # Paul in this room of this place: ds:4-7, ds:8, ds:0b and ds:114e.
        record = 0x100 + 28 * place
        kind = data[record + 8]
        write(4, (room, kind, 0x80, place + 1))
        write(8, (kind,))
        write(0x0b, (room,))
        write(0x114e, struct.pack('<H', record))
        write(0x42b2, bytes(0x16))  # the classifier's results, so that none is left from before
        return data, build, lookup, call, read, write

    failed = 0
    for name, save, patch, place, room, rows, slots, fremen, captain in RUNS:
        got = machine(save, patch, place, room)[1]()
        if got == (rows, slots, fremen, captain):
            print(f'PASS {name}: rows {[hex(r) for r in got[0]]}, chiefs {list(got[1])}, '
                  f'Fremen {got[2]}, captain {got[3]}')
        else:
            failed += 1
            print(f'FAIL {name}: rows, chiefs, Fremen, captain {got}, expected {(rows, slots, fremen, captain)}',
                  file=sys.stderr)

    # Eight chiefs in room 2, the first spoken to (ds:42c8 = 0), and troop 26
    # arriving while the talk is up or while the room's rows are.
    arrival = room_checks.EIGHT_CHIEFS_PATCH + room_checks.ARRIVAL_PATCH
    record = 0x8aa + 27 * (ARRIVING - 1)
    before = (1, 15, 14, 17, 3, 16, 12, 9)
    for name, menu, flag in (('arrival, talk open', TALK_MENU, 0), ('arrival, room shown', ROOM_MENU, 1)):
        _, build, lookup, call, read, write = machine('fort', arrival, FORT_PLACE, 2)

        def chain():
            troops, current = [], read(0x100 + 28 * FORT_PLACE + 9, 1)[0]
            while current:
                troops.append(current)
                current = read(0x8aa + 27 * (current - 1) + 1, 1)[0]
            return troops

        built = build()[1]
        write(0x42c8, (0,))
        spoken = lookup()
        write(MENU_STACK, struct.pack('<H', menu))
        write(0x2840, struct.pack('<H', MENU_STACK))
        write(0x4297, (0,))
        linked_before = ARRIVING in chain()
        call(0x9053, si=record)
        got = (built, spoken, linked_before, chain()[-1], lookup(), read(0x4297, 1)[0])
        rebuilt = build()
        got += (rebuilt[0], rebuilt[1], lookup())
        expected = (before, 1, False, ARRIVING, 1, flag, (CHIEF,), (ARRIVING,), ARRIVING)
        if got == expected:
            print(f'PASS {name}: lookup 768f-7698 gives troop {spoken} before and troop {got[4]} after '
                  f'troop {ARRIVING} arrives, ds:4297 {got[5]}; after the next build the chiefs are '
                  f'{list(got[7])} and it gives troop {got[8]}')
        else:
            failed += 1
            print(f'FAIL {name}: {got}, expected {expected}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
