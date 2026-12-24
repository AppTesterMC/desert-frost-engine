#!/usr/bin/env python3
"""Check MODIFY EQUIPMENT and ESPIONAGE over the map (DOS floppy and CD).

Floppy CS:89cc-8c37 and 77df-7802 (FINDINGS "MODIFY EQUIPMENT and ESPIONAGE on
the map"): the popup moves on to the troop's report, the troop's box stands in
its lower right corner and the place's box below it, a click on a thing in the
place's box takes it, Done brings the chief's answer (ds:23 = 0x0c), and after
ESPIONAGE's answer the popup closes to the map's own menu. The engine writes a
new game's log, and a copy of it is loaded in which troop 1 is a hired army
troop moved to the sietch beside the palace (in the place of troop 3, the
prospectors, who take no march order), with one knife unused there. No game
data is kept. On the floppy the troop's icon is clicked; the CD engine draws
no troop icons on the map, so there Paul flies to the sietch, walks in and
asks the chief for GIVE ORDERS TO TROOP.
"""
import argparse
from pathlib import Path
import sys

from PIL import Image

import dune_save_patch
from check_map_place_panel import RANGE, RELEASES, SIETCH_STATUS, TROOP, click, run

# Place 11's knives (its record's byte 22).
KNIVES = SIETCH_STATUS - 10 + 22


def check(engine, data, out, release):
    prefix, size, save_row, load_row = RELEASES[release]
    to_globe = click(160, 163) + click(35, 176)
    run(engine, data, out / 'new', to_globe + click(160, save_row) + click(160, 163), {}, release)
    start = out / 'new' / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed = start.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - size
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
    parser.add_argument('--engine', type=Path, required=True)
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
        failures += ['%s: %s' % (release, f)
                     for f in check(engine, data.resolve(strict=True), out / release, release)]
    for failure in failures:
        print('FAIL troop orders:', failure)
    if failures:
        return 1
    print('PASS troop orders: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
