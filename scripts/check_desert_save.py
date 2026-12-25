#!/usr/bin/env python3
"""Check saving and loading in the open desert (DOS floppy and CD).

The DOS programs keep other words outdoors than in a place (floppy CS:422c-42c1,
FINDINGS "A save made in the open desert"): ds:4 the longitude, ds:6 the
latitude and its fraction, ds:8 and ds:9 0xff, ds:114e 0. The engine writes a
new game's log, moves Paul to the palace front in a copy of it, walks him out,
closes the map and the book over the desert, saves, reads the file's bytes,
loads it again and walks back into the palace. A copy with ds:8 0xff and a
place's ds:6 stands for a log the engine wrote in the desert before, which
still loads in front of that place. With --original-save, a log the floppy
program wrote in the desert (chapter 11 of the captures) is loaded and saved
again. Its data segment changes in two words alone, by the original's rule:
loading opens the results page, and drawing it raises ds:a6 to today's
production so far (stock ds:a0 + spent today ds:1170 - yesterday's stock
ds:116e; floppy CS:bf2d-bf45) and keeps that figure in ds:1162 (be25). No
game data is kept.
"""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from PIL import Image, ImageChops

import dune_save_patch

SEGMENTS = {'floppy': (4718, 'DUNE21S'), 'cd': (4705, 'DUNE37S')}


def click(x, y):
    return 'click left %d %d\nwait 600\n' % (x, y)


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


def segment(packed, release):
    body = dune_save_patch.unpack(packed)
    return body[len(body) - SEGMENTS[release][0]:]


def patched(packed, release, changes):
    body = dune_save_patch.unpack(packed)
    base = len(body) - SEGMENTS[release][0]
    for offset, value in changes.items():
        body[base + offset] = value
    return bytes(dune_save_patch.pack(body, packed))


def same_view(a, b):
    return ImageChops.difference(Image.open(a).convert('RGB').crop((0, 0, 320, 152)),
                                 Image.open(b).convert('RGB').crop((0, 0, 320, 152))).getbbox() is None


def check_release(engine, data, out, release):
    failures = []
    prefix = SEGMENTS[release][1]
    # The globe's rows differ: the CD has SEE RESULTS above the logs.
    load, save = ((179, 187) if release == 'cd' else (187, 179))
    to_globe = click(160, 163) + click(35, 176)
    log1, log2 = click(160, 163), click(160, 171)
    new = out / 'new'
    run(engine, data, new, to_globe + click(160, save) + log1, {}, release)
    start = new / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % new]
    # Paul at the palace front (room 1), whose down arrow leads outdoors.
    front = patched(start.read_bytes(), release, {0x04: 1, 0x0b: 1})

    walk = out / 'walk'
    loaded = to_globe + click(160, load) + log1 + click(160, 163) + click(160, 163)
    log = run(engine, data, walk,
              loaded + click(275, 189) + click(275, 189) + click(291, 176) + 'checkpoint outdoors\n'
              + click(160, 163) + click(160, 163) + 'checkpoint after-map\n'
              + click(35, 176) + 'key ESC\nwait 600\ncheckpoint after-book\n'
              + to_globe + click(160, save) + log2,
              {prefix + '1.SAV': front}, release)
    saved = walk / 'saves' / (prefix + '2.SAV')
    if 'Desert: Paul walks out of place 0' not in log or not saved.is_file():
        return ['Paul did not walk out and save (see %s)' % walk]
    for name in ('after-map', 'after-book'):
        if not same_view(walk / 'frames' / 'outdoors.png', walk / 'frames' / (name + '.png')):
            failures.append('%s: the desert is not on screen any more (see %s)' % (name, walk))
    bytes_ = segment(saved.read_bytes(), release)
    word = lambda offset: struct.unpack_from('<H', bytes_, offset)[0]
    # One step south out of the palace, one more, one east: longitude 6422,
    # latitude -4 and 2/256 of a row.
    want = {0x04: 6422, 0x06: 0x02fc, 0x08: 0xffff, 0x114e: 0, 0x1150: 0x100}
    for offset, value in want.items():
        if word(offset) != value:
            failures.append('saved ds:%04x is %04x, not %04x' % (offset, word(offset), value))
    if bytes_[0x0b] != 6422 & 0xff:
        failures.append('saved ds:000b is %02x, not %02x' % (bytes_[0x0b], 6422 & 0xff))

    again = out / 'load'
    log = run(engine, data, again,
              to_globe + click(160, load) + log2 + click(160, 163) + click(160, 163) + 'checkpoint outdoors\n'
              + click(259, 176) + click(275, 164) + click(275, 164),
              {prefix + '2.SAV': saved.read_bytes()}, release)
    if 'Desert: the save stands at 6422/-4 fine 2, last place 0' not in log:
        failures.append('the desert log did not load outdoors (see %s)' % again)
    elif not same_view(walk / 'frames' / 'outdoors.png', again / 'frames' / 'outdoors.png'):
        failures.append('the loaded desert differs from the saved one (see %s)' % again)
    if 'Desert: Paul walks back into place 0' not in log:
        failures.append('Paul could not walk back into the palace (see %s)' % again)

    old = out / 'old'
    log = run(engine, data, old, loaded + 'checkpoint loaded\n',
              {prefix + '1.SAV': patched(front, release, {0x08: 0xff})}, release)
    if 'slot 0 loaded' not in log or 'Desert:' in log or 'Room 1 of place 0' not in log:
        failures.append('an earlier engine log made outdoors does not load in front of its place (see %s)' % old)
    return failures


def check_original(engine, data, out, path):
    packed = path.read_bytes()
    to_globe = click(160, 163) + click(35, 176)
    log = run(engine, data, out, to_globe + click(160, 187) + click(160, 163) + click(160, 179) + click(160, 171),
              {'DUNE21S1.SAV': packed}, 'floppy')
    saved = out / 'saves' / 'DUNE21S2.SAV'
    if 'Desert: the save stands at' not in log or not saved.is_file():
        return ['the original desert log did not load outdoors (see %s)' % out]
    before, after = segment(packed, 'floppy'), segment(saved.read_bytes(), 'floppy')
    word = lambda offset: struct.unpack_from('<H', before, offset)[0]
    today = max(word(0xa0) + word(0x1170) - word(0x116e), 0)
    if today >= word(0xa6):
        struct.pack_into('<H', before, 0xa6, today)
        struct.pack_into('<H', before, 0x1162, today)
    changed = ['ds:%04x %02x->%02x' % (i, a, b) for i, (a, b) in enumerate(zip(before, after)) if a != b]
    return (['loading and saving the original log changed more than the results page does: %s'
             % ', '.join(changed[:12])] if changed else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--original-save', type=Path, help='a floppy log the original wrote in the desert')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    failures = []
    releases = [('floppy', args.game_data)] + ([('cd', args.cd_data)] if args.cd_data else [])
    for release, data in releases:
        failures += ['%s: %s' % (release, f)
                     for f in check_release(engine, data.resolve(strict=True), out / release, release)]
    if args.original_save:
        failures += ['original: %s' % f for f in check_original(
            engine, args.game_data.resolve(strict=True), out / 'original',
            args.original_save.resolve(strict=True))]
    for failure in failures:
        print('FAIL desert save:', failure)
    if failures:
        return 1
    print('PASS desert save: %s (evidence: %s)' % (', '.join(r for r, _ in releases)
                                                   + (', original log' if args.original_save else ''), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
