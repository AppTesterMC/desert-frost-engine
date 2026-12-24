#!/usr/bin/env python3
"""Check the globe and its SEE RESULTS page (DOS floppy and CD).

The DOS programs put a yellow square in the globe screen's compass box and no
companion boxes beside the planet (records at floppy ds:2458, CD ds:1dc6).
SEE RESULTS (floppy CS:bcba-be24, CD bdbb-bed6) leaves a strip of each side
panel and keeps six figures and their arrows in the game data: floppy
ds:115c-116d, CD ds:115e-116f (FINDINGS "The SEE RESULTS page"). The engine
opens the page in a new game, saves, and the file's bytes are read. No game
data is kept.
"""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

from PIL import Image

import dune_save_patch

# Save prefix, data segment length, SAVE GAME row, offset of the figures.
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 0x115c), 'cd': ('DUNE37S', 4705, 187, 0x115e)}
# Harkonnen and Atreides of the controlled areas, spice and men, as the page takes them.
FIGURES = (0xa4, 0xa2, 0xa8, 0xa6, 0xac, 0xaa)


def click(x, y):
    return 'click left %d %d\nwait 600\n' % (x, y)


def run(engine, data, out, script, release):
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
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


def check_release(engine, data, out, release):
    prefix, size, save_row, previous = RELEASES[release]
    # SEE DUNE MAP, the planet button, SEE RESULTS, SAVE GAME, log 1.
    run(engine, data, out,
        click(160, 163) + click(35, 176) + 'checkpoint globe\n' + click(160, 171) + 'wait 1500\n'
        + 'checkpoint results\n' + click(160, save_row) + click(160, 163), release)
    saved = out / 'saves' / (prefix + '1.SAV')
    frames = [out / 'frames' / name for name in ('globe.png', 'results.png')]
    if not saved.is_file() or not all(f.is_file() for f in frames):
        return ['the engine did not open the page and save (see %s)' % out]
    failures = []
    globe, results = (Image.open(f).convert('RGB') for f in frames)
    r, g, b = globe.getpixel((275, 177))
    if not (r > 200 and g > 200 and b < 150):
        failures.append('the compass box of the globe has no yellow square (see %s)' % out)
    # The side panels rest 96 pixels out: their inner edge stays at x 0 to 5
    # and 314 to 319, beside the plain ground of the page.
    for left in (0, 314):
        if len(results.crop((left, 20, left + 6, 140)).getcolors(1024)) < 3:
            failures.append('no strip of the side panel at x %d on the results page (see %s)' % (left, out))
    body = dune_save_patch.unpack(saved.read_bytes())
    segment = body[len(body) - size:]
    word = lambda offset: struct.unpack_from('<H', segment, offset)[0]
    values = [word(offset) for offset in FIGURES]
    kept = [word(previous + 2 * i) for i in range(6)]
    if not all(values[0::2]) or kept != values:
        failures.append('the page kept %s for the figures %s (see %s)' % (kept, values, out))
    # A new game: up for each Harkonnen figure, level for each Atreides one.
    arrows = list(segment[previous + 12:previous + 18])
    if arrows != [1, 3, 1, 3, 1, 3]:
        failures.append('the arrows are %s, not [1, 3, 1, 3, 1, 3] (see %s)' % (arrows, out))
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
        print('FAIL results page:', failure)
    if failures:
        return 1
    print('PASS results page: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
