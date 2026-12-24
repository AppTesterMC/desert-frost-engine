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
They run outside a battle with Paul in room 2, and with him in a battle (ds:2b)
in room 1. A raid's last instructions (CS:2312-232b), which move Paul to room 1
and begin the battle, run before the builder on the eight-chief data.

The battle cases run what a period does at the end of a battle (CS:1f2f, with
its recount CS:5dfb) on states with the battle flag (ds:2b) set: one with no
attacker, so that the battle ends and a redraw is flagged, one with the
place still marked as in battle, so that it goes on and none is. Then the
builder runs, with Paul in the captain's room and in room 1, where he stands
in a battle.

These are the original's routines run on a data segment, not the game: callees
that only draw, stage the village's smugglers, stage the place for the
conditions or set the battle gauge return at once, and no click, talk, redraw
or clock is exercised.

FIGHT FOR A WHOLE DAY (CS:138b) and the redraw that ends WAIT FOR EVENING or
MORNING (CS:136d) run with their periods (CS:139f) and their drawing left out,
as far as the return from the builder they reach. The troop a period would
capture is marked before the call, and the menu records the desert's rows are
copied from, which lie outside the code segment, are written with their
command numbers.

The code segment, the saves and the emulator are
supplied by the user and are not part of the repository.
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
    # The eight in a sietch's room 2, troop 2 an unhired one: the chiefs a tap
    # opens in check_floppy_room_people.py chiefs-tap.
    ('chiefs-tap', 'fort', room_checks.CASES['chiefs-tap']['patch'], 3, 2,
     (FREMEN, CHIEF, CHIEF + 1, CHIEF + 2, CHIEF + 3, PROSPECTOR, CHIEF + 5, CHIEF + 6, CHIEF + 7),
     (1, 15, 14, 17, 3, 16, 12, 9), 30, 0),
)
# The room menu of the arrival cases' staging: ds:2598 the room's rows,
# ds:2608 the talk menu. ds:2840 points at the word naming the one that is up.
ROOM_MENU, TALK_MENU = 0x2598, 0x2608
MENU_STACK = 0x282a
# Troop 26, the ninth hired troop once it has arrived, and the fortress.
ARRIVING, FORT_PLACE = 26, 3
PERIODS = 0x139f  # the routine that passes CX periods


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

    def machine(save, patch, place, room, stubs=()):
        """The builder's run for Paul in this room, and the means to go on from there."""
        data = data_segment(saves[save][0], saves[save][1], patch)
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(CODE_SEGMENT << 4, code)
        cpu.mem_write(DATA_SEGMENT << 4, data)
        # Drawing reset, smuggler staging, place staging, the drawing at a
        # battle's end and its gauge: return at once.
        for callee in (0xa37a, 0x2630, 0x35ca, 0x0ca5, 0x6ee4) + stubs:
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
        def count_at(entry):
            hits = []
            cpu.hook_add(unicorn.UC_HOOK_CODE, lambda *_: hits.append(entry),
                         begin=(CODE_SEGMENT << 4) + entry, end=(CODE_SEGMENT << 4) + entry)
            return hits

        return data, build, lookup, call, read, write, count_at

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

    # Eight chiefs, the first spoken to (ds:42c8 = 0), and troop 26 arriving
    # while the talk is up or while the room's rows are: in room 2, or in a
    # battle in room 1.
    arrival = room_checks.EIGHT_CHIEFS_PATCH + room_checks.ARRIVAL_PATCH
    record = 0x8aa + 27 * (ARRIVING - 1)
    before = (1, 15, 14, 17, 3, 16, 12, 9)
    for name, battle, room, menu, flag in (
            ('arrival, talk open', (), 2, TALK_MENU, 0),
            ('arrival, room shown', (), 2, ROOM_MENU, 1),
            ('arrival in a battle, talk open', room_checks.BATTLE_ON_PATCH, 1, TALK_MENU, 0),
            ('arrival in a battle, room shown', room_checks.BATTLE_ON_PATCH, 1, ROOM_MENU, 1)):
        _, build, lookup, call, read, write, _ = machine('fort', arrival + battle, FORT_PLACE, room)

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

    # A raid begins around Paul in room 1 (CS:2312-232b, after the pops of bx,
    # the place he is in, and dx, its room 1): nobody is listed there before.
    data, build, _, call, read, write, _ = machine('fort', room_checks.EIGHT_CHIEFS_PATCH, FORT_PLACE, 1)
    got = (build()[1],)
    write(0x4297, (0,))
    call(0x2312, bx=struct.unpack('<H', read(6, 2))[0], dx=(data[0x100 + 28 * FORT_PLACE + 8] << 8) | 1)
    got += (read(0x2b, 1)[0], read(0x4297, 1)[0], build()[1])
    expected = ((), 1, 1, before)
    if got == expected:
        print(f'PASS a raid begins around Paul: ds:2b {got[1]}, ds:4297 {got[2]}, chiefs before none, '
              f'after the flagged build {list(got[3])}')
    else:
        failed += 1
        print(f'FAIL a raid begins around Paul: chiefs, ds:2b, ds:4297, chiefs {got}, expected {expected}',
              file=sys.stderr)

    # The held fortress two days after it fell (its record's byte 0x0b behind the
    # day), with Paul in room 3.
    data, build, _, call, read, write, _ = machine('fort', ((0x154 + 11, (30,)),), FORT_PLACE, 3)
    record = 0x100 + 28 * FORT_PLACE
    write(0x4297, (0,))
    call(0x7b90, stop=0x7bb3, di=record)
    got = (read(0x4297, 1)[0], read(4, 2), read(0x0b, 1)[0], read(record + 8, 1)[0])
    got += build()[:3]
    expected = (0x80, bytes((2, 3)), 2, 3, (FREMEN, CHIEF, CHIEF + 1, CHIEF + 2), (2, 1, 15), 30)
    if got == expected:
        print(f'PASS fortress turns sietch: redraw flag {got[0]:#x}, Paul from room 3 to room {got[2]}, '
              f'type {got[3]:#x}; rows {[hex(r) for r in got[4]]}, chiefs {list(got[5])}, Fremen {got[6]}')
    else:
        failed += 1
        print(f'FAIL fortress turns sietch: flag, ds:4-5, ds:0b, type, rows, chiefs, Fremen {got}, '
              f'expected {expected}', file=sys.stderr)

    # A period in a battle (CS:1f2f). The captain's threat list holds one
    # speaker (ds:ee 2, ds:ed 0x1d, as after Jessica); his troop's motivation
    # is 0x46. Each result: ds:2b and ds:4297 after the period, the captain in
    # the tables, ds:ee and ds:ed.
    over = room_checks.CAPTAIN_PATCH + room_checks.BATTLE_PATCH
    # The fortress's status (ds:015e, 0x18) with bit 1 as well: its battle
    # goes on (CS:5e05).
    goes_on = over + ((0x15e, (0x1a,)),)
    for name, patch, room, expected in (
            ("battle over, the captain's room", over, 3, (0, 1, 31, 0, 0x46)),
            ('battle over, room 1', over, 1, (0, 1, 0, 2, 0x1d)),
            ('battle goes on', goes_on, 3, (1, 0, 31, 2, 0x1d))):
        _, build, _, call, read, write, _ = machine('fort', patch, FORT_PLACE, room)
        captain = build()[3]
        write(0xed, (0x1d,))
        write(0xee, struct.pack('<H', 2))
        write(0x4297, (0,))
        call(0x1f2f)
        battle, redraw = read(0x2b, 1)[0], read(0x4297, 1)[0]
        if redraw:
            captain = build()[3]  # the flagged redraw builds the room's people
        got = (battle, redraw, captain, struct.unpack('<H', read(0xee, 2))[0], read(0xed, 1)[0])
        if got == expected:
            print(f'PASS {name}: ds:2b {got[0]}, ds:4297 {got[1]}, captain {got[2]}, ds:ee {got[3]:#x}, '
                  f'ds:ed {got[4]:#x}')
        else:
            failed += 1
            print(f'FAIL {name}: ds:2b, ds:4297, captain, ds:ee, ds:ed {got}, expected {expected}',
                  file=sys.stderr)

    # The verbs that pass several periods end by drawing the room again. Left
    # out: the periods, the transition and what else only draws.
    drawing = (PERIODS, 0xd59b, 0xbf7b, 0xadab, 0xd10b, 0xd343, 0x3034, 0x3144, 0x1b64, 0xc3b9)
    troop15 = 0x8aa + 27 * 14
    for name, desert, entry, periods in (('FIGHT FOR A WHOLE DAY', False, 0x138b, 16),
                                         ('the redraw of a wait in the desert', True, 0x136d, 0)):
        _, build, _, call, read, write, count_at = machine(
            'fort', room_checks.EIGHT_CHIEFS_PATCH + room_checks.BATTLE_ON_PATCH if not desert
            else room_checks.EIGHT_CHIEFS_PATCH, FORT_PLACE, 1 if not desert else 2, drawing)
        built = build()[1]
        passed = count_at(PERIODS)
        if desert:
            write(6, (0,))  # ds:6 is 0x80 only at a place
            for record, command in ((0x286e, 0x8e), (0x2876, 0x9c), (0x2846, 0x99), (0x284a, 0x9a)):
                write(record, struct.pack('<HH', command, 0))
        else:
            write(troop15 + 3, (read(troop15 + 3, 1)[0] | 0x20,))  # captured
        for offset in (0x4235, 0x42d0, 0x11d6):
            write(offset, (0,))
        write(0x2599, (0x10,))  # a later page of rows
        write(0x2598 + 2, bytes(128))
        call(entry, stop=0x3184)
        rows, at = [], 0x259a
        while struct.unpack('<H', read(at, 2))[0] and len(rows) < 32:
            rows.append(struct.unpack('<H', read(at, 2))[0] & 0x3fff)
            at += 4
        count = read(0x42c6, 1)[0]
        chiefs = tuple((struct.unpack('<H', read(0x42b4 + 2 * k, 2))[0] - 0x8aa) // 27 + 1 for k in range(count))
        got = (built, len(passed), read(0x2599, 1)[0], chiefs)
        if desert:
            expected = (before, periods, 0, ())
            listed = [r for r in rows if CAPTAIN <= r <= PROSPECTOR]
            good = got == expected and not listed and rows[:2] == [0x8e, 0x9c] and rows[2] in (0x99, 0x9a)
        else:
            expected = (before, periods, 0, (1, 14, 17, 3, 16, 12, 9))
            good = got == expected and PROSPECTOR in rows
        if good:
            print(f'PASS {name}: {got[1]} periods, then the builder with the first page of rows; '
                  f'chiefs {list(got[0])} before and {list(got[3])} after, rows {[hex(r) for r in rows]}')
        else:
            failed += 1
            print(f'FAIL {name}: chiefs before, periods, skip, chiefs {got}, rows {[hex(r) for r in rows]}, '
                  f'expected {expected}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
