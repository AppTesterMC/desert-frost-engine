#!/usr/bin/env python3
"""Check the troops on the flat map of the DOS releases (floppy and CD).

FINDINGS "The troops on the flat map of the DOS CD" and the sections after it.

Figures: both releases draw every troop's figure. Menus (CD 780a, floppy
8532): a click on a figure contacts the troop with the five rows; out of
reach or captured, NEXT TROOP and NO MORE ORDERS; marching, CHANGE
DESTINATION, NEXT TROOP and Cancel. A click on empty map or on an empty row
closes the contact (CD 5c76). FIND PROSPECTORS opens the same
contact with its ring and closes a troop box (CD 86cc, 8685), does nothing for a
troop that is not hired, takes the first troop of Paul's place below a range of
2 and centres on the prospectors' own position. Box (CD 5ce4 and
78bc): the right button on a figure shows the troop's box nearer than the
contact range, and the same figure closes it. A click in the SPICE DENSITY
panel stays with it (CD 5c7c); on a place drawn there it centres the map on the
place (CD 5923-5941). The panel's rows near a pole end at the globe's edge. The prospectors' map lesson offers Continue
only: Escape does not leave it (CD 177e, b2be). A troop a period takes out of the game
takes no order. Clock: a period passes while a contact is held, none while
the SAVE GAME list is up (CD ds:2788, floppy ds:2c74).

The engine writes a new game's log; copies of it, with troops 1 and 2 hired
at the sietch beside the palace, are loaded and clicked. The two clock cases
run in real time and take a little over a minute each. No game data is kept.

With --original DIR (pictures of the original CD: passN.script, savesN and
passN/NAME.png) the passes are replayed on the engine and compared.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from PIL import Image, ImageChops

import dune_save_patch
from check_map_place_panel import RELEASES, click, distance, share_drawn, sheet
from check_troop_orders import PLACE, TROOP_1, move_troop

# The contact range's word (the CD's data lies two bytes further).
CONTACT = {'floppy': 0x1174, 'cd': 0x1176}
ROWS = [(160, 163 + 8 * i) for i in range(5)]
FULL = '[ASK FOR MORE INFORMATION]'
FAR = '[NEXT TROOP] [NO MORE ORDERS]'
MARCHING = '[CHANGE DESTINATION] [NEXT TROOP] [  Cancel]'
ICON = re.compile(r'Map icon: troop (\d+) script \w+ sprite \d+ rect (-?\d+),(-?\d+),(-?\d+),(-?\d+)')
# The original's passes and the save each was made with.
PASSES = {'pass2': 'saves1', 'pass4': 'saves3', 'pass5': 'saves3'}


def run(engine, data, out, script, seeds, release, real_time=False):
    """Play @p script after loading nothing; returns the log."""
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    for name, packed in seeds.items():
        (out / 'saves' / name).write_bytes(packed)
    (out / 'input.script').write_text('wait 1000\n' + script + 'quit\n')
    config = ('[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\n'
              'dune_no_music=1\ndune_language=1\ndune_rng_seed=1\n') % (
                  out / 'saves', out / 'input.script', out / 'frames')
    config += 'dune_skip_cd_story=1\ndune_floppy_start=99\ndune_intro_start=99\n'
    if real_time:
        config += 'dune_real_time=true\n'
    (out / 'game.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with (out / 'stdout.log').open('w') as stream:
        subprocess.run([str(engine), '-c', str(out / 'game.ini'), '--gfx-mode=surface', '--no-fullscreen',
                        '--path=' + str(data), 'dune'], cwd=out, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, timeout=400)
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = out / 'saves' / 'dune-ios.log'
    return log.read_text(errors='replace') if log.is_file() else ''


def icons(log):
    """The records of the last map drawn: [(troop, left, top, right, bottom)]."""
    blocks, seen = [[]], set()
    for match in ICON.finditer(log):
        record = tuple(map(int, match.groups()))
        if record[0] in seen:
            blocks.append([])
            seen = set()
        seen.add(record[0])
        blocks[-1].append(record)
    return blocks[-1]


def point_of(records, troop):
    """A point that hits @p troop's figure: strictly inside it, under no later one."""
    for i, (number, left, top, right, bottom) in enumerate(records):
        if number != troop:
            continue
        inside = [(x, y) for y in range(top + 1, bottom) for x in range(left + 1, right)
                  if 4 <= x < 316 and 4 <= y < 148 and not any(
                      n and l < x < r and t < y < b for n, l, t, r, b in records[i + 1:])]
        if inside:
            middle = ((left + right) // 2, (top + bottom) // 2)
            return min(inside, key=lambda p: abs(p[0] - middle[0]) + abs(p[1] - middle[1])), top
    return None, None


class Release:
    def __init__(self, engine, data, floppy, out, release):
        self.engine, self.data, self.floppy, self.out, self.release = engine, data, floppy, out, release
        self.prefix, self.size, self.save_row, self.load_row = RELEASES[release]
        self.failures = []

    def fail(self, name, text):
        self.failures.append('%s: %s (see %s)' % (name, text, self.out / name))

    def start(self):
        to_globe = click(160, 163) + click(35, 176)
        run(self.engine, self.data, self.out / 'new', to_globe + click(160, self.save_row) + click(160, 163), {},
            self.release)
        save = self.out / 'new' / 'saves' / (self.prefix + '1.SAV')
        if not save.is_file():
            self.fail('new', 'the engine wrote no start save')
            return False
        self.packed = save.read_bytes()
        self.body = dune_save_patch.unpack(self.packed)
        self.base = len(self.body) - self.size
        body, base = self.body, self.base
        body[base + 0x04] = body[base + 0x0b] = 1  # the palace front
        body[base + PLACE + 10] = (body[base + PLACE + 10] & 0x7f) | 0x10  # visited
        move_troop(body, base, 3, 40)  # the prospectors far away
        move_troop(body, base, 2, 11)
        move_troop(body, base, 1, 11)
        for number, job in ((1, 4), (2, 0)):
            body[base + TROOP_1 + 27 * (number - 1) + 3] = job
        body[base + 0x28] = 2
        body[base + 0x2a] = 5
        self.reach = distance(self.floppy, body, base, 0, 11)
        return True

    def seed(self, reach, occupations={}, away=(), moves={}, positions={}):
        body = bytearray(self.body)
        for number in away:
            move_troop(body, self.base, number, 40)
        for number, place in moves.items():
            move_troop(body, self.base, number, place)
        struct.pack_into('<H', body, self.base + CONTACT[self.release], reach)
        for number, occupation in occupations.items():
            body[self.base + TROOP_1 + 27 * (number - 1) + 3] = occupation
        for number, position in positions.items():
            struct.pack_into('<Hh', body, self.base + TROOP_1 + 27 * (number - 1) + 6, *position)
        return {self.prefix + '1.SAV': bytes(dune_save_patch.pack(body, self.packed))}

    def map_script(self):
        return (click(160, 163) + click(35, 176) + click(160, self.load_row) + click(160, 163) + click(160, 163)
                + 'checkpoint map\n')

    def on_map(self, name, script, reach=0xff, occupations={}, real_time=False, away=(), moves={}, troop=1, positions={}):
        """Load a state, open the map, then script(figure point, figure top, records)."""
        seeds = self.seed(reach, occupations, away, moves, positions)
        log = run(self.engine, self.data, self.out / (name + '-map'), self.map_script(), seeds, self.release)
        records = icons(log)
        point, top = point_of(records, troop)
        if not point:
            self.fail(name + '-map', 'troop %d has no figure on the map' % troop)
            return None, None
        return run(self.engine, self.data, self.out / name, self.map_script() + script(point, top, records), seeds,
                   self.release, real_time), records

    def figures(self):
        log = run(self.engine, self.data, self.out / 'figures', self.map_script(), self.seed(0xff), self.release)
        drawn = {record[0] for record in icons(log)}
        if not {1, 2} <= drawn:
            self.fail('figures', 'the figures of troops 1 and 2 are not both drawn: %s' % sorted(drawn))

    def menus(self):
        # Within reach: the five rows and the ring; a click on empty map closes.
        log, _ = self.on_map('near', lambda p, top, r: click(*p) + click(60, 120 if top >= 76 else 40)
                             + click(*ROWS[0]))
        if log is not None:
            if 'Troop rows (troop 1): ' + FULL not in log:
                self.fail('near', 'no contact with the five rows')
            if 'Map icon: troop 0 ' not in log:
                self.fail('near', 'no ring round the contacted troop')
            if 'Map command: EXIT MAPS' not in log:
                self.fail('near', 'a click on empty map did not close the contact')
        # Out of reach: the short menu, NEXT TROOP, and an empty row closes.
        log, _ = self.on_map('far', lambda p, top, r: click(*p) + click(*ROWS[0]) + click(*ROWS[4])
                             + click(*ROWS[0]), reach=2)
        if log is not None:
            if 'Troop rows (troop 1): ' + FAR not in log:
                self.fail('far', 'a troop out of reach did not get NEXT TROOP and NO MORE ORDERS')
            elif 'Troop rows (troop 2): ' + FAR not in log:
                self.fail('far', 'NEXT TROOP did not go on to troop 2')
            elif 'Map command: EXIT MAPS' not in log:
                self.fail('far', 'an empty row did not close the contact')
        # Troop 2 goes away: its figure would cover a captured troop's.
        for name, occupation, rows in (('marching', 0x44, MARCHING), ('captured', 0x20, FAR)):
            log, _ = self.on_map(name, lambda p, top, r: click(*p), occupations={1: occupation}, away=(2,))
            if log is not None and 'Troop rows (troop 1): ' + rows not in log:
                self.fail(name, 'the menu is not %s' % rows)

    def lesson(self, clock):
        """The prospectors' map lesson (CD 12f8) offers Continue only: Escape does not
        leave it, and time passes again after it."""
        def script(p, top, records):
            # SELECT TROOP OCCUPATION, SPECIALIZE IN SPICE, Escape, Continue
            # until the lesson ends, CUT CONTACT.
            steps = (click(*p) + click(*ROWS[1]) + click(*ROWS[0]) + 'key ESC\nwait 1000\ncheckpoint escaped\n'
                     + click(*ROWS[0]) * 3 + click(*ROWS[4]))
            if clock:
                steps += 'wait 65000\n' + click(35, 176) + click(160, self.save_row) + click(*ROWS[1])
            return steps

        log, _ = self.on_map('lesson', script, occupations={3: 2}, away=(1, 2), moves={3: 11}, troop=3,
                             real_time=clock)
        if log is None:
            return
        if 'troop lesson action 0x10' not in log:
            self.fail('lesson', 'the lesson did not go on after Escape')
        elif clock:
            path = self.out / 'lesson' / 'saves' / (self.prefix + '2.SAV')
            if not path.is_file():
                self.fail('lesson', 'the game was not saved afterwards')
                return
            passed = struct.unpack_from('<H', path.read_bytes())[0] - struct.unpack_from('<H', self.packed)[0]
            if passed != 1:
                self.fail('lesson', '%d periods passed after the lesson, not 1' % passed)

    def markers(self):
        """Where the panel's window (80,22)-(240,111) draws the places: the window is
        centred on the palace, where Paul is, and held 42 rows from the equator."""
        tablat = (self.floppy / 'TABLAT.BIN').read_bytes()
        cells = lambda lat: 2 * struct.unpack_from('>H', tablat, 8 * abs(lat) + 2)[0]
        record = lambda i: self.body[self.base + 0x100 + 28 * i:self.base + 0x100 + 28 * (i + 1)]
        longitude, latitude = struct.unpack_from('<Hh', record(0), 2)
        centre = max(-42, min(42, latitude))
        points = {}
        for i in range(70):
            r = record(i)
            if r[0] == 0xff:
                break
            there, row = struct.unpack_from('<Hh', r, 2)
            if r[10] & 0x80 or not centre - 44 <= row <= centre + 44:
                continue
            count = cells(row)
            d = (there * count >> 16) - (longitude * count >> 16)
            d = (d + count // 2) % count - count // 2
            if -80 <= d < 80:
                points[i] = (160 + d, 22 + row - (centre - 44))
        return points

    def density(self):
        """A click in the SPICE DENSITY panel is the panel's (CD 5c7c-5c92): no
        place behind it is selected, and beside its markers nothing happens."""
        places = self.markers().values()
        empty = [(x, y) for x in (95, 130, 165, 200, 232) for y in (32, 48, 64, 80, 96)
                 if all(abs(x - a) + abs(y - b) >= 9 for a, b in places)]
        clicks = ''.join('click left %d %d\nwait 200\n' % p for p in empty)
        log, _ = self.on_map('density', lambda p, top, r: click(*ROWS[2]) + 'checkpoint density\n' + clicks)
        if log is not None and re.search(r'Map: place \d+ (\(.*\) selected|picked)', log):
            self.fail('density', 'a click in the panel picked a place')

    def density_place(self):
        """A click on a place drawn in the panel's map closes the panel and centres
        the flat map on it (CD 5923-5941)."""
        x, y = self.markers()[11]
        log, _ = self.on_map('density-place', lambda p, top, r: click(*ROWS[2]) + 'checkpoint density\n'
                             + click(x + 2, y + 1) + 'checkpoint centred\n')
        if log is None:
            return
        picked = re.findall(r'Map: place (\d+) picked in the density panel', log)
        if picked != ['11']:
            self.fail('density-place', 'the click picked %s, not place 11' % picked)
            return
        palette, frames = sheet(self.floppy, 'ONMAP.HSQ')
        image = Image.open(self.out / 'density-place' / 'frames' / 'centred.png').convert('RGB')
        near = max(share_drawn(image, palette, frames[n], x, y) for n in (122, 127)
                   for x in range(143, 152) for y in range(65, 74))
        if near < 0.6:
            self.fail('density-place', 'the sietch is not in the middle of the map (%.2f)' % near)

    def pick(self):
        """A troop's destination is taken in the density panel (CD 81ec): the marker
        within |dx| + |dy| below 9 (CD 820a), and a click outside the panel and
        the popup cancels the pick."""
        contact = lambda p, top: click(*p) + click(*ROWS[3])
        # The panel over a popup: (92,14) for a popup at the bottom, else (92,30).
        log, _ = self.on_map('pick-outside', lambda p, top, r: contact(p, top) + click(40, 140 if top >= 76 else 20)
                             + 'checkpoint after\n')
        if log is None:
            return
        after = log.split('picks a destination', 1)
        if len(after) < 2 or 'ASK FOR MORE INFORMATION' not in after[1]:
            self.fail('pick-outside', 'a click outside the panel did not cancel the pick')
        # In the popup the click is the popup's (the original's pass at (145,28)).
        log, _ = self.on_map('pick-popup', lambda p, top, r: contact(p, top) + click(40, 20 if top >= 76 else 120)
                             + 'checkpoint after\n')
        if log is not None and 'ASK FOR MORE INFORMATION' in log.split('picks a destination', 1)[-1]:
            self.fail('pick-popup', 'a click in the popup cancelled the pick')

    def rim(self):
        """The video driver ends a zoomed window's rows at the globe's edge (DNVGA
        2296, DUNEVGA 2170): with the map at its northern end the density panel
        has black corners and the rim's line."""
        north = 'click left 275 166\nwait 500\n' * 12
        log, _ = self.on_map('rim', lambda p, top, r: north + click(*ROWS[2]) + 'checkpoint density\n')
        if log is None:
            return
        image = Image.open(self.out / 'rim' / 'frames' / 'density.png').convert('RGB')
        # The window's second row (the first has the view box's dots) is 85 rows
        # from the equator: 54 points are cut from each side, the last four of
        # them the rim.
        for x, side in ((80, 1), (239, -1)):
            corner = image.getpixel((x, 23))
            line = [image.getpixel((x + side * k, 23)) for k in range(50, 54)]
            if max(corner) > 8 or not all(r > b and r > 60 for r, g, b in line[2:]):
                self.fail('rim', 'no black sky and rim at the panel\'s edge: %s %s' % (corner, line))

    def prospectors(self):
        """FIND PROSPECTORS opens the contact through the common routine (CD 5b52
        -> 86cc -> 8685): the ring, and no other box stays behind."""
        find = click(*ROWS[4])
        closed = find + 'checkpoint closed\n'
        # The hired prospectors stand with troop 1, so its box stays in view.
        state = dict(occupations={3: 2}, away=(2,), moves={3: 11})
        log, _ = self.on_map('found', lambda p, top, r: find + 'checkpoint found\n' + closed, **state)
        boxed, _ = self.on_map('found-box', lambda p, top, r: 'click right %d %d\nwait 1000\ncheckpoint box\n' % p
                               + find + 'checkpoint found\n' + closed, **state)
        if log is None or boxed is None:
            return
        if 'contact with troop 3' not in log or 'Map icon: troop 0 ' not in log.split('contact with troop 3')[1]:
            self.fail('found', 'no ring round the prospectors')
        shown = [Image.open(self.out / name / 'frames' / 'closed.png').convert('RGB').crop((0, 0, 320, 152))
                 for name in ('found', 'found-box')]
        if ImageChops.difference(*shown).getbbox():
            self.fail('found-box', 'the troop box was still there after the contact')

    def prospector_rules(self):
        """The common routine does nothing for a troop that is not hired (CD 86a0);
        below a range of 2 it is the first troop of Paul's place (86b9); the map
        centres on the prospectors' own position, marching too (5b23-5b2d)."""
        find = click(*ROWS[4])
        log, _ = self.on_map('unhired', lambda p, top, r: find, occupations={3: 0x82}, moves={3: 11})
        if log is not None and ('contact with troop' in log or 'orders for troop' in log):
            self.fail('unhired', 'prospectors who are not hired were contacted')
        # Troop 3 and then troop 1 at the palace: troop 1 heads its chain.
        log, _ = self.on_map('at-home', lambda p, top, r: find, reach=1, occupations={3: 2},
                             moves={3: 0, 1: 0}, away=(2,))
        if log is not None and 'Troops: contact with troop 1' not in log:
            self.fail('at-home', 'not the first troop of the place')
        # Marching to place 40 from the position of the sietch beside the palace.
        position = struct.unpack_from('<Hh', self.body, self.base + 0x100 + 28 * 11 + 2)
        log, _ = self.on_map('march', lambda p, top, r: find, occupations={3: 0x42}, moves={3: 40},
                             positions={3: position})
        if log is not None and ('Map: the prospectors are at %u/%d' % position not in log
                                or 'Troop rows (troop 3): ' + MARCHING not in log):
            self.fail('march', 'not centred on the marching prospectors, or no marching menu')

    def gone(self):
        """A period can take the popup's troop out of the game (here the merge of a
        troop under 200 men, CD 6d19 -> 66b1). Its popup stays; an order closes
        the contact and writes nothing into the record."""
        body = self.body
        self.body = bytearray(body)
        self.body[self.base + TROOP_1 + 0x1a] = 5
        self.body[self.base + TROOP_1 + 27 + 0x1a] = 100
        save = click(35, 176) + click(160, self.save_row) + click(*ROWS[1])
        log, _ = self.on_map('gone', lambda p, top, r: click(*p) + 'periods 20\nwait 2000\ncheckpoint period\n'
                             + click(*ROWS[0]) + 'checkpoint asked\n' + click(*ROWS[1]) + 'checkpoint closed\n' + save)
        self.body = body
        if log is None:
            return
        path = self.out / 'gone' / 'saves' / (self.prefix + '2.SAV')
        if 'troop 1 (50 men) merges' not in log:
            self.fail('gone', 'troop 1 did not leave the game in the periods')
        elif 'Troops: troop 1 is gone, no order' not in log:
            self.fail('gone', 'an order went to a troop that is gone')
        elif not path.is_file():
            self.fail('gone', 'the game was not saved afterwards')
        else:
            saved = dune_save_patch.unpack(path.read_bytes())
            record = len(saved) - self.size + TROOP_1
            if saved[record + 3] != 0xa0:
                self.fail('gone', "the gone troop's occupation is %#x" % saved[record + 3])

    def box(self):
        def script(p, top, records):
            return ('click right %d %d\nwait 1000\ncheckpoint box\n' % p
                    + 'click right %d %d\nwait 1000\ncheckpoint closed\n' % p)

        log, records = self.on_map('box', script)
        if log is not None:
            frames = self.out / 'box' / 'frames'
            left, top = next((r[1], r[2]) for r in records if r[0] == 1)
            x = left + 15
            if x >= 210:
                x -= 130
            y = min(max(top - 50, 4), 48)
            # Below the title and left of the figures.
            crop = (x + 2, y + 2, x + 70, y + 96)
            shown = {name: Image.open(frames / (name + '.png')).convert('RGB').crop(crop)
                     for name in ('map', 'box', 'closed')}
            corner = shown['box'].getpixel((shown['box'].width - 1, shown['box'].height - 1))
            if shown['box'].tobytes() == shown['map'].tobytes() or corner[2] <= corner[0]:
                self.fail('box', 'no troop box beside the figure')
            elif ImageChops.difference(shown['map'], shown['closed']).getbbox():
                self.fail('box', 'the right button on the same figure did not close the box')
        log, _ = self.on_map('box-range', lambda p, top, r: 'click right %d %d\nwait 1000\n' % p, reach=self.reach)
        if log is not None and "troop 1's box" in log:
            self.fail('box-range', 'a troop at the contact range itself has a box')

    def clock(self):
        hold = 'wait 65000\n'
        save = click(35, 176) + click(160, self.save_row)
        cases = (('held-contact', lambda p, top, r: click(*p) + hold + click(*ROWS[4]) + save + click(*ROWS[1]), 1),
                 ('held-save-list', lambda p, top, r: save + hold + click(*ROWS[1]), 0))
        for name, script, periods in cases:
            log, _ = self.on_map(name, script, real_time=True)
            if log is None:
                continue
            path = self.out / name / 'saves' / (self.prefix + '2.SAV')
            if not path.is_file():
                self.fail(name, 'the game was not saved afterwards')
                continue
            passed = struct.unpack_from('<H', path.read_bytes())[0] - struct.unpack_from('<H', self.packed)[0]
            if passed != periods:
                self.fail(name, '%d periods passed, not %d' % (passed, periods))


def originals(engine, data, folder, out):
    """Replay the original CD's passes and compare the pictures above the panel."""
    failures = []
    head = ''.join(click(*p) for p in ((160, 163), (35, 176), (160, 179), (160, 163)))
    for name, saves in PASSES.items():
        script, save = folder / (name + '.script'), folder / saves / 'DUNE37S1.SAV'
        if not script.is_file() or not save.is_file():
            continue
        lines = script.read_text().splitlines()
        first = next(i for i, line in enumerate(lines) if 'EXIT GLOBE' in line)
        body = [line.split('#')[0].strip() for line in lines[first:]]
        body = ['wait %d' % min(int(line.split()[1]), 700) if line.startswith('wait ') else line
                for line in body if line and line != 'quit']
        run(engine, data, out / name, head + '\n'.join(body) + '\n', {'DUNE37S1.SAV': save.read_bytes()}, 'cd')
        for picture in sorted((folder / name).glob('*.png')):
            ours = out / name / 'frames' / picture.name
            if not ours.is_file() or picture.name.startswith('zz'):
                continue
            a, b = (Image.open(p).convert('RGB').resize((320, 200), Image.NEAREST).crop((0, 0, 320, 152))
                    for p in (picture, ours))
            differs = sum(1 for r, g, blue in zip(*[iter(ImageChops.difference(a, b).tobytes())] * 3) if r + g + blue > 24) / (320 * 152)
            # Figures stand in other steps and the pointer is elsewhere.
            if differs > 0.07:
                failures.append('%s differs from the original in %.1f%% (see %s)' % (
                    picture.name, 100 * differs, ours))
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--original', type=Path, help="the original CD's passes and pictures")
    parser.add_argument('--no-clock', action='store_true', help='skip the cases that run in real time')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    engine = args.engine.resolve(strict=True)
    floppy = args.game_data.resolve(strict=True)
    releases = [('floppy', floppy)]
    if args.cd_data:
        releases.append(('cd', args.cd_data.resolve(strict=True)))
    failures = []
    for release, data in releases:
        case = Release(engine, data, floppy, out / release, release)
        if case.start():
            case.figures()
            case.menus()
            case.box()
            case.density()
            case.density_place()
            case.pick()
            case.rim()
            case.prospectors()
            case.prospector_rules()
            case.gone()
            case.lesson(not args.no_clock)
            if not args.no_clock:
                case.clock()
        failures += ['%s %s' % (release, f) for f in case.failures]
    if args.original and args.cd_data:
        failures += originals(engine, releases[1][1], args.original.resolve(strict=True), out / 'original')
    for failure in failures:
        print('FAIL map troops:', failure)
    if failures:
        return 1
    print('PASS map troops: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
