#!/usr/bin/env python3
"""Check the place panel on the flat map (DOS floppy and CD).

Floppy CS:6a55-6a68 and 6d50-6ffx, CD 5fb0-627e (FINDINGS "The place panel
on the flat map"): a panel 106 wide beside the place's marker, 88 rows for a
visited sietch with GO THERE FLYING AN ORNI and Cancel in the command box,
30 rows for the palace with the map's own menu, a second click on the same
place closes it, and so does SEE SPICE DENSITY. The palaces' names take a space, not "-". A rallied
troop's talk box has its head box filled as the box record says (floppy
ds:1925, colour 6; floppy only). The engine
writes a new game's log, a copy of it with the sietch beside the palace
shown and visited is loaded, and the map is clicked. No game data is kept.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

import dune_save_patch

# Save prefix, data segment length, the globe's SAVE GAME and LOAD GAME rows.
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 187), 'cd': ('DUNE37S', 4705, 187, 179)}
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


def check_release(engine, data, out, release):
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
              + click(236, 76) + click(160, 163),
              {prefix + '1.SAV': seed}, release)
    frames = {}
    for name in ('sietch', 'cancelled', 'palace', 'closed', 'density'):
        path = shown / 'frames' / (name + '.png')
        if not path.is_file():
            return ['the map was not clicked through (see %s)' % shown]
        frames[name] = Image.open(path).convert('RGB')
    failures = []

    # Floppy CS:6907-692a, CD 5b69: the frame's four outlines, dark outside.
    im = frames['cancelled']
    for k, colour in enumerate(FRAME):
        seen = {tuple(c >> 2 for c in im.getpixel(p)) for p in ((k, 100), (319 - k, 100), (10, k), (10, 151 - k))}
        if seen != {colour}:
            failures.append('outline %d of the map frame is %s, not %s (see %s)' % (k, sorted(seen), colour, shown))

    def panel(name, x, y, height):
        # One colour round the box and its black fill just inside.
        im = frames[name]
        frame = {im.getpixel(p) for p in ((x, y), (x + 105, y), (x, y + height - 1), (x + 105, y + height - 1),
                                          (x, y + height // 2))}
        return len(frame) == 1 and im.getpixel((x + 1, y + 1)) == (0, 0, 0) and frame != {(0, 0, 0)}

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
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    releases = [('floppy', args.game_data)] + ([('cd', args.cd_data)] if args.cd_data else [])
    failures = []
    for release, data in releases:
        failures += ['%s: %s' % (release, f)
                     for f in check_release(engine, data.resolve(strict=True), out / release, release)]
    for failure in failures:
        print('FAIL place panel:', failure)
    if failures:
        return 1
    print('PASS place panel: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
