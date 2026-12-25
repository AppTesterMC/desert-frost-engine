#!/usr/bin/env python3
"""Check MODIFY EQUIPMENT and ESPIONAGE over the map (DOS floppy and CD).

Floppy CS:89cc-8c37 and 77df-7802 (FINDINGS "MODIFY EQUIPMENT and ESPIONAGE on
the map"): the popup moves on to the troop's report, the troop's box stands in
its lower right corner and the place's box below it, a click on a thing in the
place's box takes it, Done brings the chief's answer (ds:23 = 0x0c), and after
ESPIONAGE's answer the popup closes to the map's own menu.

ATTACK (floppy CS:77c9, CD seg000:6a2f, the one row of a spying troop's menu)
is the ordinary job order 7823 [6a89] with job 6 for this troop alone: the
chief answers (ds:23 = 0x0a), only the sub-menu closes (cd2b), the popup stays,
and a second hired troop of the place keeps its job.

ESPIONAGE (floppy CS:77df-7802, CD seg000:6a45) asks the chief twice: about
the job (ds:23 = 0x0a) and about the march to the hidden fort (ds:23 = 0x0b,
floppy 8fd6, CD 82da). A troop already on its way there to spy makes him
refuse the second (condition 661), and the troop then keeps the plain job of
its class; else the popup shuts and it marches.

A refused order (floppy 7839-784c, CD 6a9f-6ab2: a troop repairing its
harvester refuses, condition 630) puts back the word at byte 0x12 as it was
and takes the old job again through 7865: the quarrel bits 0x30 go, the class
bit is set and the clocks restart (word 0x0a the time, 0x0c and 0x0e zero).
An accepted army or ecology job takes the harvester (7852-7859).

A march that ESPIONAGE or the search orders in the room's popup (GIVE ORDERS
TO TROOP) closes it through 8770 and ends the room's count (CD ds:46f3, zeroed
at 877a): the next contact from the map offers CUT CONTACT, not NO MORE
ORDERS. MOVE TROOP's "Done" does not go through 8770 (CD 8243, floppy 8f3f)
and the count stays; this is not checked here.

GIVE ORDERS TO TROOP opens the map's own contact, with the ring round the
troop (CD 5a17 -> 8685, 86a9).

A march ordered in the room's popup (GIVE ORDERS TO TROOP) closes it as on the
map and ends the room's count (CD ds:46f3, zeroed at 877a): contacted from the
map the marching troop has CHANGE DESTINATION, NEXT TROOP and Cancel, and the
next troop offers CUT CONTACT, not NO MORE ORDERS.

With nothing free at the place the place's box says "none", and its title,
"Sietch: (unused eqp.)", stands 5 rows lower (floppy 8b69, CD 7e58: bx grows
for the line and is not put back before 8a6a [7d59] draws the title).

The engine writes a new game's log, and a copy of it is loaded in which troop 1 is a hired army
troop moved to the sietch beside the palace (in the place of troop 3, the
prospectors, who take no march order), with one knife unused there. No game
data is kept. On the floppy the troop's icon is clicked; on the CD Paul flies to the sietch,
walks in and asks the chief for GIVE ORDERS TO TROOP.
"""
import argparse
from pathlib import Path
import sys

from PIL import Image

import dune_save_patch
from check_map_place_panel import RANGE, RELEASES, SIETCH_STATUS, TROOP, click, run

# Place 11's record (ds:100 + 11 * 28) and troop 1's (ds:8aa + 27 k).
PLACE, TROOP_1 = 0x100 + 11 * 28, 0x8aa
# Place 11's knives (its record's byte 22).
KNIVES = SIETCH_STATUS - 10 + 22


def new_game(engine, data, out, release, made={}):
    """A new game's save the engine wrote (once a release): (packed, its
    unpacked body, the data segment's offset in it), or None."""
    prefix, size, save_row, load_row = RELEASES[release]
    if release not in made:
        to_globe = click(160, 163) + click(35, 176)
        run(engine, data, out, to_globe + click(160, save_row) + click(160, 163), {}, release)
        start = out / 'saves' / (prefix + '1.SAV')
        if not start.is_file():
            return None
        made[release] = start.read_bytes()
    packed = made[release]
    body = dune_save_patch.unpack(packed)
    return packed, body, len(body) - size


def move_troop(body, base, number, place):
    """Troop @p number leaves its place's chain and heads place @p place's."""
    mine = base + TROOP_1 + 27 * (number - 1)
    old = body[mine + 4] | body[mine + 5] << 8
    if body[base + old + 9] == number:
        body[base + old + 9] = body[mine + 1]
    else:
        other = body[base + old + 9]
        while body[base + TROOP_1 + 27 * (other - 1) + 1] != number:
            other = body[base + TROOP_1 + 27 * (other - 1) + 1]
        body[base + TROOP_1 + 27 * (other - 1) + 1] = body[mine + 1]
    new = PLACE + 28 * (place - 11)
    body[mine + 1] = body[base + new + 9]
    body[base + new + 9] = number
    body[mine + 4:mine + 6] = bytes((new & 0xff, new >> 8))
    position = base + new + 2  # longitude and latitude
    body[mine + 6:mine + 10] = body[position:position + 4]


def in_sietch(engine, data, out, release):
    """A new game in which Paul stands in room 2 of place 11, a sietch, with
    troops 1 and 2 hired there and within reach of CONTACT FREMEN TROOPS."""
    start = new_game(engine, data, out, release)
    if not start:
        return None
    packed, body, base = start
    body[base + PLACE + 10] = (body[base + PLACE + 10] & 0x7f) | 0x10  # visited
    move_troop(body, base, 3, 40)  # the prospectors far away
    move_troop(body, base, 2, 11)
    move_troop(body, base, 1, 11)
    for number, job in ((1, 4), (2, 0)):
        body[base + TROOP_1 + 27 * (number - 1) + 3] = job
    body[base + 0x28] = 2  # two troops work for the Atreides
    body[base + (0x1174 if release == 'floppy' else 0x1176)] = 0xff
    body[base + 0x2a] = 5
    kind = body[base + PLACE + 8]
    body[base + 4] = body[base + 0x0b] = 2
    body[base + 5] = body[base + 8] = kind
    body[base + 7] = 11 + 1
    body[base + 0x114e] = PLACE & 0xff
    body[base + 0x114f] = PLACE >> 8
    return packed, body, base


def troop_record(body, base, number):
    return bytes(body[base + TROOP_1 + 27 * (number - 1):base + TROOP_1 + 27 * number])


def saved(shown, release, slot):
    """The troop records of save @p slot of the run, or None."""
    prefix, size = RELEASES[release][:2]
    path = shown / 'saves' / (prefix + slot + '.SAV')
    if not path.is_file():
        return None
    body = dune_save_patch.unpack(path.read_bytes())
    return body, len(body) - size


def contact_run(engine, data, out, release, orders, state, open_popup=True):
    """Load @p state, contact troop 1 from the room's map and click @p orders;
    then CUT CONTACT (when the popup stays open) and save into Log 2."""
    prefix, _, save_row, load_row = RELEASES[release]
    packed, body, _ = state
    to_globe = click(160, 163) + click(35, 176)
    # CONTACT FREMEN TROOPS: the first troop by id, troop 1.
    script = (to_globe + click(160, load_row) + click(160, 163) + click(160, 163) + click(160, 171) + orders
              + 'checkpoint ordered\n' + (click(160, 195) if open_popup else '') + click(35, 176)
              + click(160, save_row) + click(160, 171))
    # Nothing here runs on a clock: short waits keep the many cases quick.
    return run(engine, data, out, script.replace('wait 1000', 'wait 300'),
               {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))}, release)


def attack(engine, data, out, release):
    state = in_sietch(engine, data, out / 'new', release)
    if not state:
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed, body, base = state
    body[base + TROOP_1 + 3] = 5  # spying
    before = troop_record(body, base, 2)
    shown = out / 'attack'
    # CHANGE TROOP OCCUPATION, then ATTACK.
    log = contact_run(engine, data, shown, release, click(160, 171) + click(160, 163), state)
    failures = []
    for line in ('Troop rows (troop 1): [ATTACK]', 'Troops: troop 1 now ATTACK',
                 'Troops: troop 1 answers (ds:23 = 0xa)', 'Troop command: CUT CONTACT'):
        if line not in log:
            failures.append('the log has no "%s" (see %s)' % (line, shown))
    after = saved(shown, release, '2')
    if not after:
        return failures + ['no save was written after the order (see %s)' % shown]
    if after[0][after[1] + TROOP_1 + 3] != 6:
        failures.append('troop 1 has job %#x, not 6 (see %s)' % (after[0][after[1] + TROOP_1 + 3], shown))
    other = troop_record(after[0], after[1], 2)
    if other[3] != before[3]:
        failures.append('the second troop\'s job went from %#x to %#x (see %s)' % (before[3], other[3], shown))
    return failures


def espionage(engine, data, out, release, refused):
    """CHANGE TROOP OCCUPATION, ESPIONAGE on an army troop with a harvester;
    with @p refused, troop 2 is already marching to the fort to spy."""
    state = in_sietch(engine, data, out / 'new', release)
    if not state:
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed, body, base = state
    mine = base + TROOP_1
    body[mine + 0x10] |= 0x40  # a report waiting, which the order clears
    body[mine + 0x19] = 0x80  # a harvester, which the army job leaves
    fort = 0x100 + 5 * 28  # place 5, the nearest hidden fort from place 11
    if refused:
        move_troop(body, base, 2, 5)
        body[base + TROOP_1 + 27 + 3] = 0x45  # on the march, to spy
    shown = out / 'spy'
    log = contact_run(engine, data, shown, release, click(160, 171) + click(160, 171), state, refused)
    failures = []
    answers = ['Troops: troop 1 answers (ds:23 = 0xa)', 'Troops: troop 1 answers (ds:23 = 0xb)']
    for line in answers:
        if line not in log:
            failures.append('the log has no "%s" (see %s)' % (line, shown))
    if ('(refuses)' in log) != refused:
        failures.append('the second answer was%s a refusal (see %s)' % ('' if not refused else ' not', shown))
    if ('Troops: troop 1 goes spying' in log) == refused:
        failures.append('the troop did%s march (see %s)' % ('' if refused else ' not', shown))
    after = saved(shown, release, '2')
    if not after:
        return failures + ['no save was written after the order (see %s)' % shown]
    troop = troop_record(after[0], after[1], 1)
    place = troop[4] | troop[5] << 8
    want_job, want_place = (4, PLACE) if refused else (5, fort)
    if troop[3] & 0x0f != want_job or place != want_place:
        failures.append('troop 1 has occupation %#x at place %#x, not job %d at %#x (see %s)'
                        % (troop[3], place, want_job, want_place, shown))
    if troop[0x10] & 0x40:
        failures.append('the report bit of byte 0x10 stayed (see %s)' % shown)
    if troop[0x19] & 0x80:
        failures.append('the accepted job left the harvester with the troop (see %s)' % shown)
    return failures


def room_march(engine, data, out, release):
    """ESPIONAGE ordered from the chief in the room, then a contact from the map."""
    state = in_sietch(engine, data, out / 'new', release)
    if not state:
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed, body, base = state
    body[base + TROOP_1 + 3] = 4  # training for the army
    prefix, _, _, load_row = RELEASES[release]
    shown = out / 'room'
    chief = 171 if release == 'floppy' else 179  # the CD has Mixer Panel above
    log = run(engine, data, shown,
              click(160, 163) + click(35, 176) + click(160, load_row) + click(160, 163) + click(160, 163)
              + click(160, 163) + click(160, chief) + click(160, 171) + click(160, 171) + 'checkpoint spy\n'
              # CONTACT FREMEN TROOPS reaches troop 1 again, which marches now;
              # NEXT TROOP goes on to troop 2.
              + click(160, 171) + click(160, 171) + click(160, 171) + 'checkpoint contact\n',
              {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))}, release)
    spying = log.find('Troops: troop 1 goes spying')
    if spying < 0:
        return ['the order from the room did not go through (see %s)' % shown]
    opened = log.find('Troops: orders for troop 1')
    if not 0 <= opened < spying or 'Map icon: troop 0 ' not in log[opened:spying]:
        return ['GIVE ORDERS TO TROOP opened the contact without its ring (see %s)' % shown]
    later = log[spying:]
    contact = later.find('Troops: orders for troop 2')
    if contact < 0:
        return ['no contact from the map after the order (see %s)' % shown]
    if 'Troop rows (troop 1): [CHANGE DESTINATION] [NEXT TROOP]' not in later[:contact]:
        return ['the marching troop does not get its menu (see %s)' % shown]
    if 'CUT CONTACT' not in later[contact:]:
        return ['the contact from the map does not offer CUT CONTACT (see %s)' % shown]
    return []


def order(engine, data, out, release, refused):
    """CHANGE TROOP OCCUPATION, SPECIALIZE IN ARMY on a spice troop with a
    harvester; with @p refused it is repairing, has a quarrel and old clocks."""
    state = in_sietch(engine, data, out / 'new', release)
    if not state:
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed, body, base = state
    mine = base + TROOP_1
    body[base + 0x0a] |= 0x10  # Stilgar met: the Fremen will fight
    body[mine + 3] = 0  # spice mining
    body[mine + 0x19] = 0x80  # a harvester
    if refused:
        body[mine + 0x11] |= 0x02  # word 0x10 bit 0x200: repairing
        body[mine + 0x12] |= 0x20  # a quarrel
        body[mine + 0x0a:mine + 0x10] = bytes((1, 0, 0x34, 0x12, 0x78, 0x56))
    before = troop_record(body, base, 1)
    shown = out / 'order'
    log = contact_run(engine, data, shown, release, click(160, 171) + click(160, 171), state)
    failures = []
    if 'Troops: troop 1 answers (ds:23 = 0xa)' not in log or ('(refuses)' in log) != refused:
        failures.append('the chief did%s refuse (see %s)' % (' not' if refused else '', shown))
    after = saved(shown, release, '2')
    if not after:
        return failures + ['no save was written after the order (see %s)' % shown]
    troop = troop_record(after[0], after[1], 1)
    word = lambda record, at: record[at] | record[at + 1] << 8
    job = 0 if refused else 4
    if troop[3] & 0x0f != job:
        failures.append('troop 1 has occupation %#x, not job %d (see %s)' % (troop[3], job, shown))
    if bool(troop[0x19] & 0x80) != refused:
        failures.append('the harvester %s (see %s)' % ('went' if refused else 'stayed', shown))
    if refused:
        now = after[0][after[1] + 2] | after[0][after[1] + 3] << 8
        clocks = (word(troop, 0x0a), word(troop, 0x0c), word(troop, 0x0e))
        if clocks != (now, 0, 0):
            failures.append('the clocks of the refused order are %s, not (%d, 0, 0) (see %s)' % (clocks, now, shown))
        speech = (word(before, 0x12) & ~0x30) | 0x2000
        if word(troop, 0x12) != speech:
            failures.append('word 0x12 is %#x, not %#x (see %s)' % (word(troop, 0x12), speech, shown))
    return failures


def title_row(engine, data, out, release, knives):
    """MODIFY EQUIPMENT of a troop that carries a knife, @p knives unused at
    the place: the first row of the title's ink in the place's box, or None."""
    state = in_sietch(engine, data, out / 'new', release)
    if not state:
        return None
    packed, body, base = state
    body[base + TROOP_1 + 0x19] = 0x20  # carried, so that the row is offered
    # The place's stock counts what its troops carry too.
    body[base + PLACE + 20:base + PLACE + 27] = bytes((0, 0, 1 + knives, 0, 0, 0, 0))
    shown = out / 'kit'
    contact_run(engine, data, shown, release, click(160, 179), state)  # MODIFY EQUIPMENT
    path = shown / 'frames' / 'ordered.png'
    if not path.is_file():
        return None
    image = Image.open(path).convert('RGB')
    for y in range(74, 106):
        ink = [image.getpixel((x, y)) for x in range(61, 138)]
        if sum(r > 190 and 120 < g < 170 and b < 70 for r, g, b in ink) >= 3:
            return y
    return None


def title(engine, data, out, release):
    some = title_row(engine, data, out / 'some', release, 1)
    none = title_row(engine, data, out / 'none', release, 0)
    if some is None or none is None:
        return ['the place\'s box has no title (see %s)' % out]
    if none != some + 5:
        return ['the title starts at row %d with a knife unused and %d with nothing: not 5 lower (see %s)'
                % (some, none, out)]
    return []


def check(engine, data, out, release):
    prefix, _, _, load_row = RELEASES[release]
    to_globe = click(160, 163) + click(35, 176)
    start = new_game(engine, data, out / 'new', release)
    if not start:
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed, body, base = start
    body[base + 0x04] = body[base + 0x0b] = 1  # the palace front: the map menu is offered
    body[base + 0x2a] = 5  # MODIFY EQUIPMENT opens from phase 4
    body[base + SIETCH_STATUS] = (body[base + SIETCH_STATUS] & 0x7f) | 0x10
    body[base + KNIVES] = 1
    # Troop 1 leaves its place (the head of that place's chain) for place 11.
    mine = base + TROOP - 2 * 27
    left = body[mine + 4] | body[mine + 5] << 8
    assert body[base + left + 9] == 1
    body[base + left + 9] = body[mine + 1]
    body[mine + 1] = body[base + TROOP + 1]
    body[mine + 4:mine + 10] = body[base + TROOP + 4:base + TROOP + 10]
    body[base + SIETCH_STATUS - 10 + 9] = 1
    body[mine + 3] = 4  # hired, training for the army
    body[mine + 0x19] = 0  # no equipment
    body[base + RANGE] = 0xff

    shown = out / 'map'
    # The knife's column; on the CD the orni Paul flew in on stands left of it.
    knife = 136 if release == 'floppy' else 156
    if release == 'floppy':
        to_popup = click(236, 89)
    else:
        # The sietch's panel, GO THERE FLYING AN ORNI, the way in, the chief.
        to_popup = (click(236, 76) + click(160, 163) + 'wait 4000\n' + click(272, 164)
                    + click(160, 179) + click(160, 171))
    log = run(engine, data, shown,
              to_globe + click(160, load_row) + click(160, 163) + click(160, 163) + to_popup
              + click(160, 179) + 'checkpoint kit\n' + click(knife, 90) + 'checkpoint taken\n'
              + click(160, 163) + 'checkpoint done\n' + click(160, 171) + click(160, 171)
              + 'checkpoint spy\n',
              {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))}, release)
    frames = {}
    for name in ('kit', 'taken', 'done', 'spy'):
        path = shown / 'frames' / (name + '.png')
        if not path.is_file():
            return ['the troop was not clicked through (see %s)' % shown]
        frames[name] = Image.open(path).convert('RGB')
    failures = []

    def brown(colour):
        r, g, b = colour
        return 90 < r < 130 and 40 < g < 70 and b < 45

    kit = frames['kit']
    if not all(brown(kit.getpixel(p)) for p in ((60, 100), (225, 105))):
        failures.append('no box for the place\'s unused equipment under the popup (see %s)' % shown)
    # "Sietch:" and "(unused eqp.)" in the box, in orange on its brown.
    ink = [kit.getpixel((x, y)) for x in range(60, 118) for y in range(76, 96)]
    if sum(r > 190 and 120 < g < 170 and b < 70 for r, g, b in ink) < 60:
        failures.append('the place\'s box has no title (see %s)' % shown)
    for line in ('Equipment: troop 1 takes item 2', 'Troops: troop 1 answers (ds:23 = 0xc)',
                 'Troops: troop 1 answers (ds:23 = 0xa)', 'Troops: troop 1 goes spying'):
        if line not in log:
            failures.append('the log has no "%s" (see %s)' % (line, shown))
    # The popup's fill shows at (100,30) while it is open.
    if frames['spy'].getpixel((100, 30)) == kit.getpixel((100, 30)):
        failures.append('ESPIONAGE left the troop\'s popup open (see %s)' % shown)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    engine = args.engine.resolve(strict=True)
    releases = [('floppy', args.game_data)] + ([('cd', args.cd_data)] if args.cd_data else [])
    failures = []
    for release, data in releases:
        folder = data.resolve(strict=True)
        failures += ['%s: %s' % (release, f) for f in check(engine, folder, out / release, release)]
        failures += ['%s ATTACK: %s' % (release, f) for f in attack(engine, folder, out / (release + '-attack'), release)]
        for refused in (False, True):
            name = 'refused' if refused else 'accepted'
            failures += ['%s ESPIONAGE %s: %s' % (release, name, f) for f in
                         espionage(engine, folder, out / (release + '-espionage-' + name), release, refused)]
            failures += ['%s order %s: %s' % (release, name, f) for f in
                         order(engine, folder, out / (release + '-order-' + name), release, refused)]
        failures += ['%s title: %s' % (release, f) for f in title(engine, folder, out / (release + '-title'), release)]
        failures += ['%s room march: %s' % (release, f) for f in
                     room_march(engine, folder, out / (release + '-room-march'), release)]
    for failure in failures:
        print('FAIL troop orders:', failure)
    if failures:
        return 1
    print('PASS troop orders: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
