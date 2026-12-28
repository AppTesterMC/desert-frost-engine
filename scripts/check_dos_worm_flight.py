#!/usr/bin/env python3
"""Check the DOS rows and arrows of a worm ride to a point of the desert.

A new-game save of the engine is patched to phase 0x4f (a constructed state);
Paul walks out of the palace, calls a worm and rides to a point of the worm
map, in real time (tests/regression/dos-worm-flight.script). Expected, from
the original (CD 2fd7-301d and 4944, floppy 327b-32c1 and 51c7; the rows also
in the capture worm-ride-cd/cdw-12-t12): the free flight's three rows while
the ride can be steered, TOWARDS NEAREST PLACE homes on a place with SKIP TO
DESTINATION and CHANGE DESTINATION, and the ride ends there.

In the worm map's picture the typed caption stands at pen row 0x22 (CD 4679,
floppy 4e92). On the CD the map in that window and in the ride's small map
takes its colours from ORNYPAN.HSQ's 20..31 (439f), not from ONMAP.HSQ.

--data takes the CD folder or a floppy folder.
"""
import argparse
import os
from pathlib import Path
import re
import sys

from PIL import Image

from dune_dat import Dat
import dune_save_patch
from check_dos_desert_harvesters import run

LINES = (
    'Travel: riding a worm to -2',
    'Flight rows: [BACK TO STARTING POINT] [TOWARDS NEAREST PLACE] [CHANGE DESTINATION]',
    'Flight: steering, heading',
    'Flight: TOWARDS NEAREST PLACE, place 0',
    'Flight rows: [SKIP TO DESTINATION] [CHANGE DESTINATION]',
    'Flight: place 0 -> 0',
    'checkpoint arrived',
)


def ornypan_map_colours(data):
    d = Dat(data / 'DUNE.DAT').load('ORNYPAN.HSQ')
    colours, p = {}, 2
    while not (d[p] == 0xff and d[p + 1] == 0xff):
        first, count = d[p], d[p + 1]
        for i in range(count):
            colours[first + i] = tuple(v << 2 for v in d[p + 2 + 3 * i:p + 5 + 3 * i])
        p += 2 + 3 * count
    return [colours[i] for i in range(20, 32)]


def share(picture, box, colours):
    """The share of the box's pixels within one DAC step of the colours."""
    pixels = [colour for n, colour in picture.crop(box).getcolors(64000) for _ in range(n)]
    return sum(any(max(abs(a - b) for a, b in zip(p, c)) <= 3 for c in colours) for p in pixels) / len(pixels)


def pictures(out, data, cd):
    wrong = []
    paths = [out / 'frames' / f'{name}.png' for name in ('map', 'riding')]
    if not all(p.is_file() for p in paths):
        return ['no pictures of the map and the ride']
    worm_map, riding = (Image.open(p).convert('RGB') for p in paths)
    # The caption strip (77,33)-(245,41) is one colour but for the glyphs.
    strip = worm_map.getpixel((243, 33))
    rows = [y for y in range(33, 45) if any(worm_map.getpixel((x, y)) != strip for x in range(85, 150))]
    if not rows or min(rows) > 35 or worm_map.getpixel((80, 34)) != strip:
        wrong.append(f'the caption is not at pen row 0x22 (rows {rows[:12]})')
    elif any(worm_map.getpixel((x, y)) != strip for x in range(82, 240) for y in range(41, 45)
             if worm_map.getpixel((x, y)) == worm_map.getpixel((86, min(rows)))):
        wrong.append('the caption runs below its strip')
    if cd:
        colours = ornypan_map_colours(data)
        for name, picture, box in (('worm map', worm_map, (90, 50, 230, 125)), ('small map', riding, (205, 6, 315, 56))):
            found = share(picture, box, colours)
            if found < 0.75:
                wrong.append(f'the {name} is not in ORNYPAN colours ({found:.0%})')
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--recorded-input', action='store_true',
                        help='also exercise the recording-mode input loop without creating a video')
    args = parser.parse_args()
    regression = Path(__file__).resolve().parents[1] / 'tests/regression'
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    cd = (data / 'DNCDPRG.EXE').exists()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    save_script, ride_script = out / 'save.script', out / 'ride.script'
    text = (regression / 'cd-desert-save.script').read_text()
    ride = (regression / 'dos-worm-flight.script').read_text()
    if not cd:
        text = text.replace('click left 160 187      # SAVE GAME', 'click left 160 179      # SAVE GAME')
        ride = ride.replace('click left 160 179      # LOAD GAME', 'click left 160 187      # LOAD GAME')
    save_script.write_text(text)
    ride_script.write_text(ride)
    prefix = 'DUNE37S' if cd else 'DUNE21S'
    wrong = []
    code = run(engine, data, save_script, out, 'save', False)
    saved = out / 'saves' / f'{prefix}2.SAV'
    if code or not saved.is_file():
        wrong.append(f'no new-game save (exit {code})')
    else:
        packed = saved.read_bytes()
        body = bytearray(dune_save_patch.unpack(packed))
        body[len(body) - (4705 if cd else 4718) + 0x2a] = 0x4f  # the worm phase
        (out / 'saves' / f'{prefix}1.SAV').write_bytes(dune_save_patch.pack(body, packed))
        # /dev/null is not a directory: the optional frame recorder is enabled
        # for the input-loop test but cannot create any frame or video files.
        recording = f'dune_record={os.devnull}/dune-flight-test\n' if args.recorded_input else ''
        code = run(engine, data, ride_script, out, 'ride', True, recording)
        path = out / 'saves' / 'dune-ios.log'
        log = path.read_text(errors='replace') if path.is_file() else ''
        if code:
            wrong.append(f'engine exit {code}')
        position = 0
        for part in LINES:
            found = log.find(part, position)
            if found < 0:
                wrong.append(f'missing or out of order: {part}')
                break
            position = found + len(part)
        if args.recorded_input:
            departure = log.find('Travel: riding a worm to -2')
            riding = log.find('checkpoint riding', departure)
            if departure >= 0 and riding >= 0:
                days = [int(day) for day in re.findall(r'Clock: day (\d+)', log[departure:riding])]
                if days and max(days) > 2:
                    wrong.append('game clock raced during recorded free flight')
        wrong += pictures(out, data, cd)
    if wrong:
        print('FAIL worm flight: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS worm flight ({"CD" if cd else "floppy"}): steered, sent home and arrived; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
