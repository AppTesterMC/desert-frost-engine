#!/usr/bin/env python3
"""Run the original room-people builder on the saves of the room checks.

The builder (floppy CS:3334 with its troop classifier CS:33cb-3499; CD
seg000:3090 with its classifier 3127) is executed by itself in a CPU
emulator over the data segment of a save, with Paul put in one room of one
place. The rows it writes, its chief slots, its Fremen and its captain are
compared with what check_floppy_room_people.py expects of the engine for
the same save and the same staging patch.

The arrival cases go on in the same emulator: the lookup GIVE ORDERS uses
(floppy CS:768f-7698, CD 68f5-6902; the chief's troop ds:42b4[ds:42c8] or
ds:4758[ds:476c]), then the routine for the arrival of a troop (floppy
CS:9053, CD 8357) for a troop due at the fortress, the lookup again, the
builder again and the lookup once more. The menu that is up (ds:2840 on the
floppy, ds:21da on the CD), the talk's or the room's, is read before the
arrival flags a redraw (ds:4297, CD ds:473b). They run outside a battle with
Paul in room 2, and with him in a battle (ds:2b) in room 1. A raid's last
instructions (floppy CS:2312-232b, CD 1ffa-2013), which move Paul to room 1
and begin the battle, run before the builder on the eight-chief data.

The battle cases run what a period does at the end of a battle (floppy
CS:1f2f, CD 1bec, with their recounts CS:5dfb and CD 503c) on states with
the battle flag (ds:2b) set: one with no attacker, so that the battle ends
and a redraw is flagged, one with the place still marked as in battle, so
that it goes on and none is. Then the builder runs, with Paul in the
captain's room and in room 1, where he stands in a battle.

The conversion case runs the routine that turns a taken fortress into a
sietch (floppy CS:7b90-7baf, CD 6e28-6e47) with Paul in its room 3: the
redraw flag's bit 7 (which needs no room menu and no room number), Paul's room
and the place type, and the builder after it.

--release cd runs the same cases on the CD program's seg000 (the file's
bytes 0x200-0x10200, checked by SHA-256). The CD data segment is built the
way check_floppy_room_people.py builds the CD states: the engine's own CD
start save, its bytes below ds:1158 (the offsets the engine reads the same
on both releases) taken from the floppy fortress or village save, and the
case's patch on top. The CD's COMMAND ids of the people rows are the floppy's
plus 0x0a (the chiefs 0x87-0x8e, the prospectors' chief 0x8f, and the captain,
the Fremen, the smuggler and Harah); each case's expected rows are the floppy's
with that offset, and a mismatch is reported with the ids it found.

These are the original's routines run on a data segment, not the game: callees
that only draw, stage the village's smugglers, stage the place for the
conditions or set the battle gauge return at once, and no click, talk, redraw
or clock is exercised.

FIGHT FOR A WHOLE DAY (floppy CS:138b, CD 0fc5) and the redraw that ends WAIT
FOR EVENING or MORNING (CS:136d, CD 0fa7) run with their periods (CS:139f, CD
0fd9) and their drawing left out, as far as the return from the builder they
reach. The troop a period would capture is marked before the call, and the
menu records the desert's rows are copied from, which are in no save, are
written with their command numbers.

The programs, the saves and the emulator are supplied by the user and are not
part of the repository.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

import check_floppy_room_people as room_checks
import dune_save_patch

FLOPPY_CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
CD_PROGRAM_SHA256 = '5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9'
VILLAGE_SHA256 = room_checks.CASES['village']['sha256']
CODE_SEGMENT = 0x1000
DATA_SEGMENT = CODE_SEGMENT + 0xecf   # the floppy's data group; its stack lives there too
CD_CODE_SEGMENT, CD_DATA_SEGMENT = 0x1000, 0x3000   # the CD's data is kept apart from its code
SAVED_DATA = 4718                     # bytes of the floppy data segment kept in a save
RETURN = 0xfffe

# The addresses of each release. The CD's data offsets are the floppy's
# minus 0x68a (rows) or plus 0x4a4 (chiefs' and troops' tables), as the
# builder, the arrival and the lookup show in f2cd.py.
RELEASES = {
    'floppy': dict(
        id_offset=0, entry=0x3334, stubs=(0xa37a, 0x2630, 0x35ca, 0x0ca5, 0x6ee4), lookup=(0x768f, 0x769c),
        arrival=0x9053, battle=0x1f2f, rows=0x2596, room_menu=0x2598, count=0x42c6, slots=0x42b4,
        fremen=0x42b2, captain=0x42c4, chief=0x42c8, flag=0x4297, menu_pointer=0x2840,
        menu_stack=0x282a, talk_menu=0x2608, conversion=(0x7b90, 0x7bb3), raid=0x2312, periods=0x139f,
        drawing=(0xd59b, 0xbf7b, 0xadab, 0xd10b, 0xd343, 0x3034, 0x3144, 0x1b64, 0xc3b9), fight_day=0x138b,
        wait_redraw=0x136d, built=0x3184, quiet=(0x4235, 0x42d0, 0x11d6),
        desert_rows=((0x286e, 0x8e), (0x2876, 0x9c), (0x2846, 0x99), (0x284a, 0x9a))),
    'cd': dict(
        id_offset=0x0a, entry=0x3090, stubs=(0x98e6, 0x2318, 0x331e, 0x0b21, 0x6144), lookup=(0x68f5, 0x6902),
        arrival=0x8357, battle=0x1bec, rows=0x1f0c, room_menu=0x1f0e, count=0x476a, slots=0x4758,
        fremen=0x4756, captain=0x4768, chief=0x476c, flag=0x473b, menu_pointer=0x21da,
        menu_stack=0x21c4, talk_menu=0x1f7e, conversion=(0x6e28, 0x6e4b), raid=0x1ffa, periods=0x0fd9,
        drawing=(0xdbb2, 0xc07c, 0xae04, 0xd717, 0xd95b, 0x2d74, 0x2e98, 0x17e6, 0xc4cd), fight_day=0x0fc5,
        wait_redraw=0x0fa7, built=0x2edd, quiet=(0x46d9, 0x4774, 0x11c9),
        desert_rows=((0x220c, 0x98), (0x2214, 0xa8), (0x21e0, 0xa5), (0x21e4, 0xa6))),
}

# COMMAND1 ids of the rows: 0x7a the captain, 0x7b the smuggler, 0x7c the
# Fremen, 0x76 Harah; the chiefs and the prospectors per release (RELEASES).
CAPTAIN, SMUGGLER, FREMEN, HARAH = 0x7a, 0x7b, 0x7c, 0x76

# The floppy's expectations: (case, save, staging patch, place, room, rows,
# chief slots, Fremen, captain). The rows use the floppy's COMMAND ids; the
# CD run adds the release's id_offset (released).
FLOPPY_CHIEF, FLOPPY_PROSPECTOR = 0x7d, 0x85
RUNS = (
    ('held-fort room 2', 'fort', (), 3, 2, (FLOPPY_CHIEF, FLOPPY_CHIEF + 1), (1, 15), 0, 0),
    ('held-fort room 3', 'fort', (), 3, 3, (FREMEN, FLOPPY_CHIEF), (2,), 30, 0),
    ('captain', 'fort', room_checks.CAPTAIN_PATCH, 3, 3, (CAPTAIN, FREMEN, FLOPPY_CHIEF), (2,), 30, 31),
    ('captain-record', 'fort', room_checks.CASES['captain-record']['patch'], 3, 3,
     (CAPTAIN, FREMEN, FLOPPY_CHIEF), (2,), 30, 31),
    ('chiefs-eight', 'fort', room_checks.EIGHT_CHIEFS_PATCH, 3, 2,
     (FLOPPY_CHIEF, FLOPPY_CHIEF + 1, FLOPPY_CHIEF + 2, FLOPPY_CHIEF + 3, FLOPPY_PROSPECTOR, FLOPPY_CHIEF + 5,
      FLOPPY_CHIEF + 6, FLOPPY_CHIEF + 7),
     (1, 15, 14, 17, 3, 16, 12, 9), 0, 0),
    # The ninth hired troop (26) took the first slot again; the count is 1.
    ('chiefs-nine', 'fort', room_checks.NINE_CHIEFS_PATCH, 3, 2, (FLOPPY_CHIEF,), (26,), 0, 0),
    ('village', 'village', (), 20, 1, (SMUGGLER, HARAH), (), 0, 0),
    # The eight in a sietch's room 2, troop 2 an unhired one: the chiefs a tap
    # opens in check_floppy_room_people.py chiefs-tap.
    ('chiefs-tap', 'fort', room_checks.CASES['chiefs-tap']['patch'], 3, 2,
     (FREMEN, FLOPPY_CHIEF, FLOPPY_CHIEF + 1, FLOPPY_CHIEF + 2, FLOPPY_CHIEF + 3, FLOPPY_PROSPECTOR,
      FLOPPY_CHIEF + 5, FLOPPY_CHIEF + 6, FLOPPY_CHIEF + 7),
     (1, 15, 14, 17, 3, 16, 12, 9), 30, 0),
)
# Troop 26, the ninth hired troop once it has arrived, and the fortress.
ARRIVING, FORT_PLACE = 26, 3


def released(release, rows):
    """The floppy's expected rows with the release's COMMAND id offset (0 on the floppy, 0x0a on the CD)."""
    return tuple(row + RELEASES[release]['id_offset'] for row in rows)


def floppy_data_segment(path, expected_sha256, patch):
    packed = path.read_bytes()
    if hashlib.sha256(packed).hexdigest() != expected_sha256:
        raise SystemExit(f'{path} is not the save these cases were read from')
    body = bytearray(dune_save_patch.unpack(packed))
    base = len(body) - SAVED_DATA
    for offset, values in patch:
        body[base + offset:base + offset + len(values)] = bytes(values)
    return bytes(body[base:])


def cd_data_segment(cd_start, floppy_save, expected_sha256, patch):
    """The CD state of check_floppy_room_people.py (room_checks.cd_save), as its data segment."""
    packed = floppy_save.read_bytes()
    if hashlib.sha256(packed).hexdigest() != expected_sha256:
        raise SystemExit(f'{floppy_save} is not the save these cases were read from')
    body = dune_save_patch.unpack(room_checks.cd_save(cd_start, packed, patch))
    return bytes(body[len(body) - room_checks.CD_SEGMENT:])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--release', choices=sorted(RELEASES), default='floppy')
    parser.add_argument('--floppy-code', type=Path, help='the 64 KiB floppy code segment of the original')
    parser.add_argument('--cd-program', type=Path, help='DNCDPRG.EXE (its seg000 is read at file offset 0x200)')
    parser.add_argument('--cd-start', type=Path, help='a DUNE37S1.SAV the CD engine wrote at the start of a game')
    parser.add_argument('--fort-save', type=Path, required=True, help='the held-fortress DUNE21S1.SAV')
    parser.add_argument('--village-save', type=Path, required=True, help="the smugglers' village DUNE21S1.SAV")
    parser.add_argument('--unicorn-dir', type=Path)
    args = parser.parse_args()
    release = args.release
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    import unicorn
    from unicorn import x86_const as x
    constants = RELEASES[release]

    if release == 'floppy':
        if not args.floppy_code:
            parser.error('--release floppy needs --floppy-code')
        code = args.floppy_code.read_bytes()
        if len(code) != 65536 or hashlib.sha256(code).hexdigest() != FLOPPY_CODE_SHA256:
            raise SystemExit('unexpected floppy code segment')
        code_segment, data_segment_no = CODE_SEGMENT, DATA_SEGMENT
    else:
        if not (args.cd_program and args.cd_start):
            parser.error('--release cd needs --cd-program and --cd-start')
        program = args.cd_program.read_bytes()
        if hashlib.sha256(program).hexdigest() != CD_PROGRAM_SHA256:
            raise SystemExit('unexpected DNCDPRG.EXE')
        code = program[0x200:0x10200]
        code_segment, data_segment_no = CD_CODE_SEGMENT, CD_DATA_SEGMENT

    saves = {'fort': (args.fort_save, room_checks.FORT), 'village': (args.village_save, VILLAGE_SHA256)}

    def state(save, patch):
        path, sha = saves[save]
        if release == 'floppy':
            return floppy_data_segment(path, sha, patch)
        return cd_data_segment(args.cd_start.read_bytes(), path, sha, patch)

    def machine(save, patch, place, room, stubs=()):
        """The builder's run for Paul in this room, and the means to go on from there."""
        data = state(save, patch)
        cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
        cpu.mem_map(0, 0x100000)
        cpu.mem_write(code_segment << 4, code)
        cpu.mem_write(data_segment_no << 4, data)
        # Drawing reset, smuggler staging, place staging, the drawing at a
        # battle's end and its gauge: return at once.
        for callee in constants['stubs'] + stubs:
            cpu.mem_write((code_segment << 4) + callee, b'\xc3')

        def write(offset, values):
            cpu.mem_write((data_segment_no << 4) + offset, bytes(values))

        def read(offset, size):
            return bytes(cpu.mem_read((data_segment_no << 4) + offset, size))

        def word(offset):
            return struct.unpack('<H', read(offset, 2))[0]

        def troop(pointer):
            return (pointer - 0x8aa) // 27 + 1 if pointer >= 0x8aa else 0

        def call(entry, stop=RETURN, **registers):
            for register, value in ((x.UC_X86_REG_CS, code_segment), (x.UC_X86_REG_DS, data_segment_no),
                                    (x.UC_X86_REG_ES, data_segment_no), (x.UC_X86_REG_SS, data_segment_no),
                                    (x.UC_X86_REG_SP, 0xffee)):
                cpu.reg_write(register, value)
            for name, value in registers.items():
                cpu.reg_write(getattr(x, 'UC_X86_REG_' + name.upper()), value)
            write(0xffee, struct.pack('<H', RETURN))
            cpu.emu_start((code_segment << 4) + entry, (code_segment << 4) + stop, count=200000)
            if cpu.reg_read(x.UC_X86_REG_IP) != stop:
                raise SystemExit(f'the routine at {entry:04x} did not reach {stop:04x}')

        rows_at, room_menu = constants['rows'], constants['room_menu']
        count_at, slots_at = constants['count'], constants['slots']
        fremen_at, captain_at, chief_at = constants['fremen'], constants['captain'], constants['chief']

        def build():
            # The room rows as the builder's caller leaves them: the header
            # (room_menu), one row, the end.
            write(room_menu, b'\xff\x00' + struct.pack('<HHH', 1, 0, 0))
            write(room_menu + 8, bytes(120))
            call(constants['entry'])
            got_rows = []
            offset = room_menu + 6
            while len(got_rows) <= 40:
                row = word(offset)
                if not row:
                    break
                got_rows.append(row & 0x3fff)
                offset += 4
            count = read(count_at, 1)[0]
            return (tuple(got_rows), tuple(troop(word(slots_at + 2 * k)) for k in range(count)),
                    troop(word(fremen_at)), troop(word(captain_at)))

        def lookup():
            """The troop record of the chief spoken to: the slot named by ds:chief, the slot table entry."""
            call(constants['lookup'][0], stop=constants['lookup'][1])
            return troop(cpu.reg_read(x.UC_X86_REG_SI))

        # Paul in this room of this place: ds:4-7, ds:8, ds:0b and ds:114e.
        record = 0x100 + 28 * place
        kind = data[record + 8]
        write(4, (room, kind, 0x80, place + 1))
        write(8, (kind,))
        write(0x0b, (room,))
        write(0x114e, struct.pack('<H', record))
        write(fremen_at, bytes(0x16))  # the classifier's results, so that none is left from before

        def hits_at(entry):
            hits = []
            cpu.hook_add(unicorn.UC_HOOK_CODE, lambda *_: hits.append(entry),
                         begin=(code_segment << 4) + entry, end=(code_segment << 4) + entry)
            return hits

        return data, build, lookup, call, read, write, hits_at

    failed = 0
    for name, save, patch, place, room, rows, slots, fremen, captain in RUNS:
        expected = (released(release, rows), slots, fremen, captain)
        got = machine(save, patch, place, room)[1]()
        if got == expected:
            print(f'PASS {release} {name}: rows {[hex(r) for r in got[0]]}, chiefs {list(got[1])}, '
                  f'Fremen {got[2]}, captain {got[3]}')
        else:
            failed += 1
            print(f'FAIL {release} {name}: rows, chiefs, Fremen, captain {got}, expected {expected}',
                  file=sys.stderr)

    # Eight chiefs, the first spoken to (chief cursor = 0), and troop 26 arriving
    # while the talk is up or while the room's rows are: in room 2, or in a
    # battle in room 1.
    arrival = room_checks.EIGHT_CHIEFS_PATCH + room_checks.ARRIVAL_PATCH
    record = 0x8aa + 27 * (ARRIVING - 1)
    before = (1, 15, 14, 17, 3, 16, 12, 9)
    flag_at, menu_pointer, menu_stack = constants['flag'], constants['menu_pointer'], constants['menu_stack']
    talk_menu, room_menu = constants['talk_menu'], constants['room_menu']
    for name, battle, room, menu, flag in (
            ('arrival, talk open', (), 2, talk_menu, 0),
            ('arrival, room shown', (), 2, room_menu, 1),
            ('arrival in a battle, talk open', room_checks.BATTLE_ON_PATCH, 1, talk_menu, 0),
            ('arrival in a battle, room shown', room_checks.BATTLE_ON_PATCH, 1, room_menu, 1)):
        _, build, lookup, call, read, write, _ = machine('fort', arrival + battle, FORT_PLACE, room)

        def chain():
            troops, current = [], read(0x100 + 28 * FORT_PLACE + 9, 1)[0]
            while current:
                troops.append(current)
                current = read(0x8aa + 27 * (current - 1) + 1, 1)[0]
            return troops

        built = build()[1]
        write(constants['chief'], (0,))
        spoken = lookup()
        write(menu_stack, struct.pack('<H', menu))
        write(menu_pointer, struct.pack('<H', menu_stack))
        write(flag_at, (0,))
        linked_before = ARRIVING in chain()
        call(constants['arrival'], si=record)
        got = (built, spoken, linked_before, chain()[-1], lookup(), read(flag_at, 1)[0])
        rebuilt = build()
        got += (rebuilt[0], rebuilt[1], lookup())
        expected = (before, 1, False, ARRIVING, 1, flag, released(release, (FLOPPY_CHIEF,)), (ARRIVING,), ARRIVING)
        if got == expected:
            print(f'PASS {release} {name}: lookup gives troop {spoken} before and troop {got[4]} after '
                  f'troop {ARRIVING} arrives, redraw flag {got[5]}; after the next build the chiefs are '
                  f'{list(got[7])} and it gives troop {got[8]}')
        else:
            failed += 1
            print(f'FAIL {release} {name}: {got}, expected {expected}', file=sys.stderr)

    # A raid begins around Paul in room 1 (floppy CS:2312-232b, after the pops
    # of bx, the place he is in, and dx, its room 1; CD 1ffa-2013): nobody is
    # listed there before.
    data, build, _, call, read, write, _ = machine('fort', room_checks.EIGHT_CHIEFS_PATCH, FORT_PLACE, 1)
    got = (build()[1],)
    write(flag_at, (0,))
    call(constants['raid'], bx=struct.unpack('<H', read(6, 2))[0], dx=(data[0x100 + 28 * FORT_PLACE + 8] << 8) | 1)
    got += (read(0x2b, 1)[0], read(flag_at, 1)[0], build()[1])
    expected = ((), 1, 1, before)
    if got == expected:
        print(f'PASS {release} a raid begins around Paul: ds:2b {got[1]}, redraw flag {got[2]}, chiefs before none, '
              f'after the flagged build {list(got[3])}')
    else:
        failed += 1
        print(f'FAIL {release} a raid begins around Paul: chiefs, ds:2b, redraw flag, chiefs {got}, '
              f'expected {expected}', file=sys.stderr)

    # The held fortress two days after it fell (its record's byte 0x0b behind the
    # day), with Paul in room 3.
    data, build, _, call, read, write, _ = machine('fort', ((0x154 + 11, (30,)),), FORT_PLACE, 3)
    record = 0x100 + 28 * FORT_PLACE
    write(flag_at, (0,))
    start, stop = constants['conversion']
    call(start, stop=stop, di=record)
    got = (read(flag_at, 1)[0], read(4, 2), read(0x0b, 1)[0], read(record + 8, 1)[0])
    got += build()[:3]
    expected = (0x80, bytes((2, 3)), 2, 3, released(release, (FREMEN, FLOPPY_CHIEF, FLOPPY_CHIEF + 1,
                                                             FLOPPY_CHIEF + 2)), (2, 1, 15), 30)
    if got == expected:
        print(f'PASS {release} fortress turns sietch: redraw flag {got[0]:#x}, Paul from room 3 to room {got[2]}, '
              f'type {got[3]:#x}; rows {[hex(r) for r in got[4]]}, chiefs {list(got[5])}, Fremen {got[6]}')
    else:
        failed += 1
        print(f'FAIL {release} fortress turns sietch: flag, ds:4-5, ds:0b, type, rows, chiefs, Fremen {got}, '
              f'expected {expected}', file=sys.stderr)

    # A period in a battle. The captain's threat list holds one speaker (ds:ee 2,
    # ds:ed 0x1d, as after Jessica); his troop's motivation is 0x46. Each result:
    # ds:2b and the redraw flag after the period, the captain in the tables,
    # ds:ee and ds:ed.
    over = room_checks.CAPTAIN_PATCH + room_checks.BATTLE_PATCH
    # The fortress's status (ds:015e, 0x18) with bit 1 as well: its battle goes on.
    goes_on = over + ((0x15e, (0x1a,)),)
    for name, patch, room, expected in (
            ("battle over, the captain's room", over, 3, (0, 1, 31, 0, 0x46)),
            ('battle over, room 1', over, 1, (0, 1, 0, 2, 0x1d)),
            ('battle goes on', goes_on, 3, (1, 0, 31, 2, 0x1d))):
        _, build, _, call, read, write, _ = machine('fort', patch, FORT_PLACE, room)
        captain = build()[3]
        write(0xed, (0x1d,))
        write(0xee, struct.pack('<H', 2))
        write(flag_at, (0,))
        call(constants['battle'])
        battle, redraw = read(0x2b, 1)[0], read(flag_at, 1)[0]
        if redraw:
            captain = build()[3]  # the flagged redraw builds the room's people
        got = (battle, redraw, captain, struct.unpack('<H', read(0xee, 2))[0], read(0xed, 1)[0])
        if got == expected:
            print(f'PASS {release} {name}: ds:2b {got[0]}, redraw flag {got[1]}, captain {got[2]}, '
                  f'ds:ee {got[3]:#x}, ds:ed {got[4]:#x}')
        else:
            failed += 1
            print(f'FAIL {release} {name}: ds:2b, redraw flag, captain, ds:ee, ds:ed {got}, expected {expected}',
                  file=sys.stderr)

    # The verbs that pass several periods end by drawing the room again. Left
    # out: the periods, the transition and what else only draws.
    troop15 = 0x8aa + 27 * 14
    room_menu_at = constants['room_menu']
    skip_at = room_menu_at + 1  # the page of rows (ds:2599, CD ds:1f0f)
    offset = constants['id_offset']
    for name, desert, entry, periods in (('FIGHT FOR A WHOLE DAY', False, constants['fight_day'], 16),
                                         ('the redraw of a wait in the desert', True, constants['wait_redraw'], 0)):
        _, build, _, call, read, write, hits = machine(
            'fort', room_checks.EIGHT_CHIEFS_PATCH + room_checks.BATTLE_ON_PATCH if not desert
            else room_checks.EIGHT_CHIEFS_PATCH, FORT_PLACE, 1 if not desert else 2,
            constants['drawing'] + (constants['periods'],))
        built = build()[1]
        passed = hits(constants['periods'])
        if desert:
            write(6, (0,))  # ds:6 is 0x80 only at a place
            for record, command in constants['desert_rows']:
                write(record, struct.pack('<HH', command, 0))
        else:
            write(troop15 + 3, (read(troop15 + 3, 1)[0] | 0x20,))  # captured
        for quiet in constants['quiet']:
            write(quiet, (0,))
        write(skip_at, (0x10,))  # a later page of rows
        write(room_menu_at + 2, bytes(128))
        call(entry, stop=constants['built'])
        rows, at = [], room_menu_at + 2
        while struct.unpack('<H', read(at, 2))[0] and len(rows) < 32:
            rows.append(struct.unpack('<H', read(at, 2))[0] & 0x3fff)
            at += 4
        count = read(constants['count'], 1)[0]
        chiefs = tuple((struct.unpack('<H', read(constants['slots'] + 2 * k, 2))[0] - 0x8aa) // 27 + 1
                       for k in range(count))
        got = (built, len(passed), read(skip_at, 1)[0], chiefs)
        prospector = FLOPPY_PROSPECTOR + offset
        if desert:
            expected = (before, periods, 0, ())
            listed = [r for r in rows if CAPTAIN + offset <= r <= prospector]
            seen, waits = [c for _, c in constants['desert_rows'][:2]], [c for _, c in constants['desert_rows'][2:]]
            good = got == expected and not listed and rows[:2] == seen and rows[2] in waits
        else:
            expected = (before, periods, 0, (1, 14, 17, 3, 16, 12, 9))
            good = got == expected and prospector in rows
        if good:
            print(f'PASS {release} {name}: {got[1]} periods, then the builder with the first page of rows; '
                  f'chiefs {list(got[0])} before and {list(got[3])} after, rows {[hex(r) for r in rows]}')
        else:
            failed += 1
            print(f'FAIL {release} {name}: chiefs before, periods, skip, chiefs {got}, '
                  f'rows {[hex(r) for r in rows]}, expected {expected}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
