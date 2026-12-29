#!/usr/bin/env python3
"""Check the place panel on the flat map (DOS floppy and CD).

Floppy CS:6a55-6a68 and 6d50-6ffx, CD 5fb0-627e (FINDINGS "The place panel
on the flat map"): a panel 106 wide beside the place's marker, 88 rows for a
visited sietch with GO THERE FLYING AN ORNI and Cancel in the command box,
30 rows for the palace with the map's own menu, a second click on the same
place closes it, and so does SEE SPICE DENSITY. The palaces' names take a space, not "-". A rallied
troop's talk box has its head box filled as the box record says (floppy
ds:1925, colour 6; floppy only).

The map's frame is dark outside and light inside (floppy CS:6907-692a, CD
5b69). Paul's own sign (ICONES 0x4c, floppy CS:70b4, CD 6314) stands on the
map at (x - 13, y - 10) of his position: in the palace, in the sietch after
the flight and in the open desert, where the map also opens round him; the
arrows move it with the map and the window cuts it off at its edges. A
sietch farther from Paul than the contact range (floppy CS:6bb5-6bcb, CD
5e15-5e2b) is ONMAP 127 instead of 122 on the map and ICONES 0x3f instead of
0x3a in the density window; at the range itself it is near, and Paul's own
position counts in the open desert. The engine writes a new game's log, a copy of it with the sietch beside the palace
shown and visited is loaded, and the map is clicked. No game data is kept.
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

from PIL import Image

import dune_save_patch
import dune_sprite_sheet

# Save prefix, data segment length, the globe's SAVE GAME and LOAD GAME rows.
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 187), 'cd': ('DUNE37S', 4705, 187, 179)}
# The contact range's word (the CD's data lies two bytes further).
CONTACT = {'floppy': 0x1174, 'cd': 0x1176}
# Place 11, a sietch east of the palace: the status byte of its record.
SIETCH_STATUS = 0x100 + 11 * 28 + 10
# Troop 3's record (at that sietch), and the contact range's byte.
TROOP = 0x8aa + 2 * 27
RANGE = 0x1174
# The flat map's frame, from the outer outline in (colours 0xf6, 0xf8, 0xfa,
# 0xfc on the screen), in the VGA's six bits, as the original's pictures of
# both releases show it.
FRAME = ((20, 28, 37), (26, 34, 44), (33, 41, 50), (41, 48, 56))


def click(x, y):
    return 'click left %d %d\nwait 1000\n' % (x, y)


# The map's arrows and its centre button.
LEFT, RIGHT, DOWN, CENTRE = click(260, 177), click(291, 177), click(275, 188), click(275, 177)
UP = click(275, 166)


def sheet(floppy, name):
    """A sprite sheet of the floppy's files: its palette and its frames."""
    return dune_sprite_sheet.sprites(dune_sprite_sheet.unhsq((floppy / name).read_bytes()))


def paul_sign(floppy):
    """ICONES frame 0x4c: width, height, palette indices."""
    return sheet(floppy, 'ICONES.HSQ')[1][0x4c]


def share_drawn(image, palette, sprite, left, top):
    """The share of the sprite's opaque pixels that stand at (left, top), in the VGA's six bits."""
    width, height, pixels = sprite
    same = [tuple(c >> 2 for c in image.getpixel((left + i, top + j))) ==
            tuple(c >> 2 for c in palette[pixels[j][i]])
            for j in range(height) for i in range(width) if pixels[j][i]]
    return sum(same) / len(same)


def distance(floppy, body, base, place, other):
    """Floppy CS:89a0 from one place's record to another's."""
    record = lambda index: struct.unpack_from('<Hh', body, base + 0x100 + 28 * index + 2)
    (longitude, latitude), (there, row) = record(place), record(other)
    tablat = (floppy / 'TABLAT.BIN').read_bytes()
    cells = 2 * struct.unpack_from('>H', tablat, 8 * abs(latitude) + 2)[0]
    unit = (131072 + cells) // (2 * cells)  # ds:43C7
    along = abs((there - longitude + 0x8000) % 0x10000 - 0x8000) // unit
    return max(along, abs(row - latitude))


def check_far(engine, data, out, release, floppy, body, base, packed):
    """The sietch beside the palace, on either side of the contact range."""
    prefix, _, _, load_row = RELEASES[release]
    palette, frames = sheet(floppy, 'ONMAP.HSQ')
    near, far = frames[122], frames[127]
    reach = distance(floppy, body, base, 0, 11)
    load = click(160, 163) + click(35, 176) + click(160, load_row) + click(160, 163) + click(160, 163)

    def seeded(value, changes=()):
        copy = bytearray(body)
        struct.pack_into('<H', copy, base + CONTACT[release], value)
        for offset, word in changes:
            struct.pack_into('<H', copy, base + offset, word)
        return {prefix + '1.SAV': bytes(dune_save_patch.pack(copy, packed))}

    failures, windows = [], {}
    for name, value in (('below', reach - 1), ('at', reach), ('above', reach + 1)):
        away = out / name
        run(engine, data, away, load + 'checkpoint map\n' + click(160, 179) + 'checkpoint window\n', seeded(value),
            release)
        if not (away / 'frames' / 'window.png').is_file():
            return ['the map was not clicked through (see %s)' % away]
        im = Image.open(away / 'frames' / 'map.png').convert('RGB')
        # The marker's middle is at (236,76), the sprites are 27 x 14.
        wanted, other = (far, near) if name == 'below' else (near, far)
        if share_drawn(im, palette, wanted, 223, 69) < 1 or share_drawn(im, palette, other, 223, 69) == 1:
            failures.append('the sietch %d cells away is not %s with the range %d (see %s)'
                            % (reach, 'far' if name == 'below' else 'near', value, away))
        windows[name] = Image.open(away / 'frames' / 'window.png').convert('RGB').crop((80, 22, 240, 111))
    if windows['at'].tobytes() != windows['above'].tobytes():
        failures.append('the density window shows a sietch at the range as far (see %s)' % (out / 'at'))
    if windows['at'].tobytes() == windows['below'].tobytes():
        failures.append('the density window has no far mark (see %s)' % (out / 'below'))

    # Eight rows from the sietch in the open desert, a range of 10: near,
    # though the palace Paul left is out of reach of it. The map opens round
    # Paul, so the marker is 32 rows above the middle; a troop's figure covers
    # part of it.
    longitude, latitude = struct.unpack_from('<Hh', body, base + 0x100 + 28 * 11 + 2)
    away = out / 'beside'
    run(engine, data, away, load + 'checkpoint map\n', seeded(10, (
        (4, longitude), (6, (latitude + 8) & 0xff), (8, 0xffff), (0x114e, 0))), release)
    path = away / 'frames' / 'map.png'
    if not path.is_file():
        return failures + ['the desert map did not open (see %s)' % away]
    im = Image.open(path).convert('RGB')
    if max(share_drawn(im, palette, near, x, y) for x in range(140, 155) for y in range(30, 45)) < 0.75:
        failures.append('the sietch beside Paul in the desert is not near (see %s)' % away)
    return failures


def sign_at(image, sign, left, top):
    """The pixels of the sign with its corner at (left, top) that show in the
    map's window, or 0 when the picture does not hold it there: each palette
    index must show one colour, the sign's three reds three different ones."""
    width, height, pixels = sign
    seen, count = {}, 0
    for j in range(height):
        for i in range(width):
            x, y = left + i, top + j
            if not pixels[j][i] or not (4 <= x < 316 and 4 <= y < 148):
                continue
            if seen.setdefault(pixels[j][i], image.getpixel((x, y))) != image.getpixel((x, y)):
                return 0
            count += 1
    reds = [seen[index] for index in (0x61, 0x62, 0x66) if index in seen]
    return count if len(set(reds)) == len(reds) else 0


def signs(image, sign):
    """Where the window shows at least 30 pixels of the sign."""
    return [(x, y) for y in range(4, 148) for x in range(-17, 316) if sign_at(image, sign, x, y) >= 30]


def run(engine, data, out, script, seeds, release):
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    for name, packed in seeds.items():
        (out / 'saves' / name).write_bytes(packed)
    (out / 'input.script').write_text('wait 1000\n' + script + 'quit\n')
    config = ('[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\n'
              'dune_no_music=1\ndune_language=1\ndune_rng_seed=1\n') % (
                  out / 'saves', out / 'input.script', out / 'frames')
    config += 'dune_skip_cd_story=1\n' if release == 'cd' else 'dune_floppy_start=99\ndune_intro_start=99\n'
    (out / 'game.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with (out / 'stdout.log').open('w') as stream:
        subprocess.run([str(engine), '-c', str(out / 'game.ini'), '--gfx-mode=surface', '--no-fullscreen',
                        '--path=' + str(data), 'dune'], cwd=out, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, timeout=180)
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = out / 'saves' / 'dune-ios.log'
    return log.read_text(errors='replace') if log.is_file() else ''


def check_release(engine, data, out, release, floppy):
    prefix, size, save_row, load_row = RELEASES[release]
    to_globe = click(160, 163) + click(35, 176)
    run(engine, data, out / 'new', to_globe + click(160, save_row) + click(160, 163), {}, release)
    start = out / 'new' / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed = start.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - size
    # Paul at the palace front (room 1): the menu is offered from rooms 1 and 2.
    body[base + 0x04] = body[base + 0x0b] = 1
    body[base + SIETCH_STATUS] = (body[base + SIETCH_STATUS] & 0x7f) | 0x10
    body[base + 0x2a] = 5  # the story phase from which SEE SPICE DENSITY opens
    seed = bytes(dune_save_patch.pack(body, packed))

    shown = out / 'map'
    log = run(engine, data, shown,
              to_globe + click(160, load_row) + click(160, 163) + click(160, 163)
              + click(236, 76) + 'checkpoint sietch\n' + click(160, 171) + 'checkpoint cancelled\n'
              + click(158, 75) + 'checkpoint palace\n' + click(158, 75) + 'checkpoint closed\n'
              # The palace's panel, then SEE SPICE DENSITY, which closes it.
              + click(158, 75) + click(160, 179) + 'checkpoint density\n' + click(160, 179)
              # The flight to the sietch, and the map from there.
              + click(236, 76) + click(160, 163) + 'wait 3000\n' + click(160, 163) + 'checkpoint arrived\n',
              {prefix + '1.SAV': seed}, release)
    frames = {}
    for name in ('sietch', 'cancelled', 'palace', 'closed', 'density', 'arrived'):
        path = shown / 'frames' / (name + '.png')
        if not path.is_file():
            return ['the map was not clicked through (see %s)' % shown]
        frames[name] = Image.open(path).convert('RGB')
    sign = paul_sign(floppy)
    failures = check_far(engine, data, out / 'far', release, floppy, body, base, packed)

    # Floppy CS:6907-692a, CD 5b69: the frame's four outlines, dark outside.
    im = frames['cancelled']
    for k, colour in enumerate(FRAME):
        seen = {tuple(c >> 2 for c in im.getpixel(p)) for p in ((k, 100), (319 - k, 100), (10, k), (10, 151 - k))}
        if seen != {colour}:
            failures.append('outline %d of the map frame is %s, not %s (see %s)' % (k, sorted(seen), colour, shown))

    # "You are here": Paul in the middle, so the sign at (160 - 13, 76 - 10).
    for name, place in (('cancelled', 'the palace'), ('arrived', 'the sietch')):
        if sign_at(frames[name], sign, 147, 66) != 144:
            failures.append('no sign of Paul at (147,66) in %s (see %s)' % (place, shown))

    # Paul alone in the desert, 66 rows south: the map opens round him; three
    # steps of an arrow take him to the right and the left edge. A step down
    # moves the view's centre to row 75 only, where the original holds it
    # (floppy CS:b5c0-b5f2), so the sign rises 36 lines and a second step
    # leaves it there; two steps up from the middle take Paul out of the
    # window.
    desert = bytearray(body)
    struct.pack_into('<HH', desert, base + 4, 6422, 66)
    struct.pack_into('<H', desert, base + 8, 0xffff)
    struct.pack_into('<H', desert, base + 0x114e, 0)
    desert[base + 0x0b] = 6422 & 0xff
    away = out / 'desert'
    away_log = run(engine, data, away,
              to_globe + click(160, load_row) + click(160, 163) + click(160, 163) + 'checkpoint open\n'
              + LEFT * 3 + 'checkpoint right\n' + CENTRE + 'checkpoint back\n' + RIGHT * 3 + 'checkpoint left\n'
              + CENTRE + DOWN + 'checkpoint top\n' + DOWN + 'checkpoint held\n'
              + CENTRE + UP * 2 + 'checkpoint off\n',
              {prefix + '1.SAV': bytes(dune_save_patch.pack(desert, packed))}, release)
    if 'Desert: the save stands at 6422/66' not in away_log:
        return failures + ['the desert log did not load (see %s)' % away]
    for name, x, y, count in (('open', 147, 66, 144), ('right', 297, 66, 136), ('back', 147, 66, 144),
                              ('left', -4, 66, 98), ('top', 147, 30, 144), ('held', 147, 30, 144)):
        path = away / 'frames' / (name + '.png')
        if not path.is_file():
            return failures + ['the desert map was not clicked through (see %s)' % away]
        im = Image.open(path).convert('RGB')
        if sign_at(im, sign, x, y) != count:
            failures.append('the sign is not at (%d,%d) on the desert map "%s" (see %s)' % (x, y, name, away))
        # The window cuts it off: the frame beside it stays.
        if any(tuple(c >> 2 for c in im.getpixel((edge, y + 4))) != colour
               for k, colour in enumerate(FRAME) for edge in (k, 319 - k)):
            failures.append('the frame beside the sign is painted over on "%s" (see %s)' % (name, away))
    off = away / 'frames' / 'off.png'
    if not off.is_file() or signs(Image.open(off).convert('RGB'), sign):
        failures.append('a sign shows although Paul is below the window (see %s)' % away)

    def panel(name, x, y, height):
        # One colour round the box and its fill just inside: colour 0x10, black on
        # the floppy, the dark brown VIRGIN.HNM left there on the CD.
        im = frames[name]
        frame = {im.getpixel(p) for p in ((x, y), (x + 105, y), (x, y + height - 1), (x + 105, y + height - 1),
                                          (x, y + height // 2))}
        fill = (56, 32, 32) if release == 'cd' else (0, 0, 0)
        return len(frame) == 1 and im.getpixel((x + 1, y + 1)) == fill and frame != {fill}

    # The sietch's panel is at (121,32), 88 rows; the palace's at (175,61), 30.
    if not panel('sietch', 121, 32, 88):
        failures.append('no 88-row panel at (121,32) for the sietch (see %s)' % shown)
    if panel('cancelled', 121, 32, 88):
        failures.append('Cancel left the panel up (see %s)' % shown)
    if not panel('palace', 175, 61, 30):
        failures.append('no 30-row panel at (175,61) for the palace (see %s)' % shown)
    if panel('closed', 175, 61, 30):
        failures.append('a second click did not close the panel (see %s)' % shown)
    # The palace panel's right edge shows beside the density window.
    if frames['density'].getpixel((280, 75)) == frames['palace'].getpixel((280, 75)):
        failures.append('the palace panel stayed behind the density window (see %s)' % shown)
    if 'Map command: SEE SPICE DENSITY' not in log:
        failures.append('SEE SPICE DENSITY was not clicked (see %s)' % shown)
    if 'Map: place 0 (Carthag (Atreides)) selected' not in log:
        failures.append('the palace is not named "Carthag (Atreides)" (see %s)' % shown)
    for line in ('Map command:   Cancel', 'Map command: GO THERE FLYING AN ORNI', 'Travel: to place 11'):
        if line not in log:
            failures.append('the log has no "%s" (see %s)' % (line, shown))
    if release == 'cd':
        return failures  # the engine draws no troop icons to click there
    # The troop at that sietch, rallied and within reach: its talk box.
    body[base + TROOP + 3] &= 0x7f
    body[base + RANGE] = 0xff
    troop = out / 'troop'
    log = run(engine, data, troop,
              to_globe + click(160, load_row) + click(160, 163) + click(160, 163) + click(236, 89)
              + 'checkpoint talk\n',
              {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))}, release)
    path = troop / 'frames' / 'talk.png'
    if 'Map: troop 3 selected by icon' not in log or not path.is_file():
        return failures + ['the troop was not contacted (see %s)' % troop]
    # Where the portrait leaves the head box bare it shows colour 6, a brown.
    im = Image.open(path).convert('RGB')
    right = [im.getpixel((x, y)) for x in range(64, 69) for y in range(10, 68)]
    # The portrait has 14 such pixels there itself; 96 with the box's fill.
    if sum(r > 150 and 70 < g < 100 and b < 30 for r, g, b in right) < 50:
        failures.append('the head box of the troop is not filled with colour 6 (see %s)' % troop)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    releases = [('floppy', args.game_data)] + ([('cd', args.cd_data)] if args.cd_data else [])
    floppy = args.game_data.resolve(strict=True)
    failures = []
    for release, data in releases:
        failures += ['%s: %s' % (release, f)
                     for f in check_release(engine, data.resolve(strict=True), out / release, release, floppy)]
    for failure in failures:
        print('FAIL place panel:', failure)
    if failures:
        return 1
    print('PASS place panel: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
