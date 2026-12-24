#!/usr/bin/env python3
"""Check the turn of a page of the book on either DOS release.

At every turn the original flips the little open book on the panel (ICONES 10
and 11 at (27,158), the other way round going back; floppy CS:b132-b16e, CD
seg000:b1af-b1eb), stops the running sound, plays effect 2 (SD2 on the floppy,
SN2 on the CD) and curls the old page over to the new one with driver effect
0x0e (DNVGA 29d1, DUNEVGA 2871): 58 steps, one each retrace.

The engine runs in real time with its movie recording on. The book is opened on
a new game and turned: from the cover, forwards, backwards, to the cover, to a
topic from the cover and from inside (back to the cover, then forward), by the
halves of the page, and past the last page (one more turn, after which a
further Next does nothing). On the CD that turn keeps the page and the credits
video follows. On the floppy it uncovers the sky and the dunes, and the
production credits roll up over them until a page is turned back (floppy
CS:afb3-afd1, 0a1f, task 0b06). A tap made while a page is turning is not
counted. A tap on the book's part of the panel beside the two pages closes
the book (floppy b116, CD b18b).

Every recorded step's view must be the one computed here by a transliteration
of the driver's routine (DUNEVGA 2871-2a65; the CD's code is the same), from
the screen before the turn and the screen after it. The two panel pictures
must be ICONES 10 and 11, and the rest of the panel unchanged.

--data takes the CD folder or a floppy folder.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

import dune_dat
import dune_sprite_sheet

STEPS = 58
VIEW = 320 * 152


# --- DUNEVGA effect 0x0e, instruction by instruction -----------------------

def prepare(source, shade):
    """29f2: the page turned a quarter, 200 wide, its colours 60 and 61 lighter
    (2a07-2a40); then 68 rows of 8 bytes copied from 54 rows above (2a4f)."""
    turned = [0] * 64000
    si, di = 0xf9ff, 0
    for _ in range(0x140):
        at = si
        for _ in range(0x32):
            for offset in (0, 0x140, 0x280, 0x3c0):
                turned[di] = shade.get(source[at - offset], source[at - offset])
                di += 1
            at -= 0x500
        si -= 1
    di = 0x62a0
    for _ in range(0x44):
        for i in range(8):
            turned[di + i] = turned[di - 0x2a30 + i]
        di += 8 + 0xc0
    return turned


def flap(screen, turned, x, y):
    """28f6: a triangle of the turned page, one column shorter each row."""
    si = 200 * ((0x140 - x + 1) & 0xffff) - 0x98
    if x < 0x98:
        si += 0x98 - x
    ax = 0x98 - y
    if x < ax:
        ax = x
    di = y * 320 + x - ax

    def copy(count):
        nonlocal si, di
        screen[di:di + count] = turned[si:si + count]
        si += count
        di += count

    while True:
        copy(ax >> 1 << 1)
        si += 0xc8 - ax
        di += 0x140 - ax
        ax -= 1
        copy(ax >> 1 << 1)
        copy(1)
        si += 0xc8 - ax
        di += 0x140 - ax
        ax -= 1
        if ax <= 0:
            return


def uncover_forward(screen, page, di, x, y):
    """294c: the strip of the new page the flap has moved off."""
    ax = 0x98 - y
    bx = x - ax
    if bx < 0:
        ax += bx

    def copy(at, count):
        screen[at:at + count] = page[at:at + count]

    if x > 0x138:
        for dx in range(8):
            copy(di, dx)
            di += 0x13f
        ax -= 8
        if ax <= 0:
            return
    while True:
        copy(di, 8)
        di += 8 + 0x137
        ax -= 1
        if not ax:
            break
    if bx < 0:
        for dx in range(8, 0, -1):
            copy(di, dx)
            di += 0x140


def uncover_back(screen, page, di, y):
    """29a2: the rows above the fold and the column right of it."""
    if di < 0x98 + 8:
        return

    def copy(at, count):
        screen[at:at + count] = page[at:at + count]

    ax = 0x98
    if y > 0:
        ax += 8 - y
        di -= ax + 0xa00
        for _ in range(8):
            copy(di, ax >> 1 << 1)
            di += 0x140
        ax -= 8
    else:
        di -= ax + 8
    while ax:
        copy(di, 8)
        di += 8 + 0x138
        ax -= 1


def curl(old, new, forward, shade):
    """The screen after each of the effect's steps (2887-28b7, 28c9-28f3)."""
    screen = list(old)
    turned = prepare(old if forward else new, shade)
    for s in range(144, -313, -8) if forward else range(-312, 152, 8):
        x, y = (320, s) if s >= 0 else (320 + s, 0)
        di = y * 320 + x
        if forward:
            uncover_forward(screen, new, di, x, y)
        else:
            uncover_back(screen, new, di, y)
        flap(screen, turned, x, y)
        yield screen[:VIEW]


# --- the recording ---------------------------------------------------------

def durations():
    return [50, 50] + [(n + 1) * 1000 // 70 - n * 1000 // 70 for n in range(STEPS)] + [1]


def turns(movie):
    frames = sorted(movie.glob('*.bmp'))
    lengths = [int(p.stem.split('-d')[1]) for p in frames]
    want, found, i = durations(), [], 0
    while i + len(want) <= len(frames):
        if lengths[i:i + len(want)] == want:
            found.append(frames[i:i + len(want)])
            i += len(want)
        else:
            i += 1
    return found


def screen_of(path, colours):
    """The picture as colour numbers, one for each VGA 6-bit colour."""
    with Image.open(path) as picture:
        data = picture.convert('RGB').tobytes()
    out = []
    for i in range(0, len(data), 3):
        key = (data[i] >> 2, data[i + 1] >> 2, data[i + 2] >> 2)
        out.append(colours.setdefault(key, len(colours)))
    return out


def load(data, name):
    if (data / 'DNCDPRG.EXE').is_file():
        return dune_dat.Dat(data / 'DUNE.DAT').load(name)
    return dune_dat.load_file(data / name)


def sheet_colour(sheet, wanted):
    end = sheet[0] | sheet[1] << 8
    pos = 2
    while pos + 2 <= end:
        start, count = sheet[pos], sheet[pos + 1]
        pos += 2
        if start == 0xff and count == 0xff:
            break
        if start == 0 and count == 1:
            pos += 3
            continue
        count = count or 256
        if start <= wanted < start + count:
            at = pos + 3 * (wanted - start)
            return tuple(sheet[at:at + 3])
        pos += 3 * count
    raise SystemExit('BOOK.HSQ has no colour %d' % wanted)


def check_turn(frames, forward, pictures, shade_of):
    colours = {}
    shade = {colours.setdefault(a, len(colours)): colours.setdefault(b, len(colours)) for a, b in shade_of}
    shown = [screen_of(p, colours) for p in frames]
    first, second, new = shown[0], shown[1], shown[-1]
    # The two pictures of the panel: an ICONES colour is one screen colour.
    mapping = {}
    for screen, number in zip((first, second), (10, 11) if forward else (11, 10)):
        width, height, pixels = pictures[number]
        for y in range(height):
            for x in range(width):
                if pixels[y][x] and mapping.setdefault(pixels[y][x], screen[(158 + y) * 320 + 27 + x]) != \
                        screen[(158 + y) * 320 + 27 + x]:
                    return 'the panel picture is not ICONES %d' % number
    box = lambda i: 27 <= i % 320 < 58 and 158 <= i // 320 < 187
    if any(a != b for i, (a, b) in enumerate(zip(first, second)) if i >= VIEW and not box(i)):
        return 'the panel changed outside the two pictures'
    for n, view in enumerate(curl(first, new, forward, shade)):
        got = shown[2 + n]
        wrong = sum(a != b for a, b in zip(view, got))
        if wrong:
            return 'step %d of the curl: %d pixels are not the driver\'s' % (n + 1, wrong)
        outside = sum(a != b for i, (a, b) in enumerate(zip(first, got)) if i >= VIEW and not box(i))
        if outside:
            return 'step %d: the panel changed' % (n + 1)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    cd = (data / 'DNCDPRG.EXE').is_file()
    release = 'CD' if cd else 'floppy'
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for sub in ('saves', 'frames', 'movie'):
        (out / sub).mkdir()

    _, icons = dune_sprite_sheet.sprites(load(data, 'ICONES.HSQ'))
    book = load(data, 'BOOK.HSQ')
    shade_of = [(sheet_colour(book, a), sheet_colour(book, a + 2)) for a in (0x60, 0x61)]

    def click(x, y):
        return 'click left %d %d\nwait 2000\n' % (x, y)

    open_book, next_page, previous, all_topics = (48, 166), (53, 181), (32, 181), (160, 163)
    right_half, left_half = (240, 80), (80, 80)
    script = 'wait 1500\n' + click(*open_book)
    # The expected turns, in order: True is forward.
    turns_wanted = []
    for point, turned in ((next_page, [True]), (next_page, [True]), (previous, [False]), (previous, [False]),
                          (previous, []), (all_topics, [True]), (all_topics, [False, True]),
                          (right_half, [True]), (left_half, [False])):
        script += click(*point)
        turns_wanted += turned
    (out / 'input.script').write_text(script + 'quit\n')
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_real_time=true\n'
                      f'savepath={out}/saves\ndune_checkpoint_dir={out}/frames\n'
                      f'dune_record={out}/movie\ndune_input={out}/input.script\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves/dune-ios.log'
    wrong = []

    def run():
        for _ in range(5):  # the dummy video driver sometimes fails before the engine starts
            with (out / 'stdout.log').open('w') as stream:
                result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                         '--no-fullscreen', f'--path={data}', 'dune:dune'],
                                        cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
            if result.returncode == 0 or log_path.is_file():
                break
        for audio in out.rglob('audio.raw'):
            audio.unlink()
        if result.returncode:
            wrong.append(f'engine exit {result.returncode}')
        return log_path.read_text(errors='replace') if log_path.is_file() else ''

    def check(log, expected):
        logged = [line.split()[4] == 'forward' for line in log.splitlines()
                  if line.startswith('Book: the page turns ')]
        found = turns(out / 'movie')
        sound = 'SN2.HSQ' if cd else 'SD2.HSQ'
        if logged != expected or len(found) != len(expected):
            wrong.append('turns logged %s and %d recorded, expected %s' %
                         (['fb'[not t] for t in logged], len(found), ['fb'[not t] for t in expected]))
            return found
        if log.count('(%s)' % sound) != len(expected):
            wrong.append('not every turn played ' + sound)
        for number, (frames, forward) in enumerate(zip(found, expected), 1):
            problem = check_turn(frames, forward, icons, shade_of)
            if problem:
                wrong.append(f'turn {number}: {problem}')
        return found

    check(run(), turns_wanted)
    checked = len(turns_wanted)

    # Past the last page: Next until nothing turns, then back to the last page.
    for folder in ('movie', 'saves'):
        for old in (out / folder).iterdir():
            old.unlink()
    script = 'wait 1500\n' + click(*open_book)
    script += click(*next_page) * 12
    script += 'checkpoint roll1\nwait 4000\ncheckpoint roll2\n'
    script += click(*previous)
    (out / 'input.script').write_text(script + 'quit\n')
    log = run()
    logged = [line.split()[4] == 'forward' for line in log.splitlines() if line.startswith('Book: the page turns ')]
    expected = [True] * (len(logged) - 1) + [False]
    if not 2 <= len(logged) <= 12:
        wrong.append('past the end: %d turns for twelve Next and one Previous' % len(logged))
    else:
        found = check(log, expected)
        checked += len(expected)
        if len(found) == len(expected):
            colours = {}
            end = found[-2]
            kept = screen_of(end[0], colours)[:VIEW] == screen_of(end[-1], colours)[:VIEW]
            if cd:
                if not kept:
                    wrong.append('past the end: the turn does not keep the last page')
                if screen_of(end[-1], colours)[:VIEW] != screen_of(found[-1][-1], colours)[:VIEW]:
                    wrong.append('past the end: Previous does not show the last page again')
            else:
                if kept:
                    wrong.append('past the end: the turn does not uncover the credits picture')
                roll = [screen_of(out / 'frames' / f'roll{n}.png', colours)[:VIEW] for n in (1, 2)]
                if roll[0] == roll[1]:
                    wrong.append('past the end: the credits do not move')
                for line in ('Book: the credits roll', 'Book: the credits stop'):
                    if log.count(line) != 1:
                        wrong.append(f'past the end: "{line}" {log.count(line)} times')
                if screen_of(found[-3][-1], colours)[:VIEW] != screen_of(found[-1][-1], colours)[:VIEW]:
                    wrong.append('past the end: Previous does not show the last page again')

    # A second tap 100 ms after the first is during the turn: one turn each way.
    for folder in ('movie', 'saves'):
        for old in (out / folder).iterdir():
            old.unlink()
    script = 'wait 1500\n' + click(*open_book)
    script += 'click left %d %d\nwait 100\n' % next_page + click(*next_page) + click(*previous)
    (out / 'input.script').write_text(script + 'quit\n')
    check(run(), [True, False])
    checked += 2

    # The panel's block round the two pages closes the book: its left edge and
    # its lower right corner.
    for point in ((10, 195), (85, 195)):
        for folder in ('movie', 'saves'):
            for old in (out / folder).iterdir():
                old.unlink()
        (out / 'input.script').write_text('wait 1500\n' + click(*open_book) + click(*point) + 'quit\n')
        if 'Book: closed' not in run():
            wrong.append('a tap at %d,%d does not close the book' % point)

    if wrong:
        print(f'FAIL book turn ({release}): ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS book turn ({release}): {checked} turns, each step as the driver draws it, and the two panel '
          f'pictures; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
