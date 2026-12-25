#!/usr/bin/env python3
"""Check Duncan's report on yesterday's spice (DOS floppy and CD).

At each new day the DOS programs keep the finished day's production in ds:ae,
what it gained over the day before in ds:b0 and what it lost in ds:b2 (floppy
CS:1fca-1fdc, CD 1c87-1c99). Two of Duncan's lines wait for one of them
(conditions 172 and 173 of his second list) and the floppy's print them.

The engine writes a new game's log. A copy of it has Duncan beside Paul, a
stock of 500 and yesterday's stock of 100, so the first new day finds a
production of 400 and the second one none. Each copy is loaded, the days pass,
Duncan is asked, and the log and the saved words are read. No game data is
kept.
"""
import argparse
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

import dune_save_patch

# Save prefix, data segment length, the globe's SAVE GAME and LOAD GAME rows,
# yesterday's stock (the CD's data lies two bytes further).
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 187, 0x116e), 'cd': ('DUNE37S', 4705, 187, 179, 0x1170)}
DUNCAN = 0xfd8 + 3 * 16
# Duncan's row in the throne room (the CD has Mixer Panel above the people).
ROW = {'floppy': 179, 'cd': 187}
# Days passed, the condition of the line, the words ds:ae, ds:b0 and ds:b2,
# what the floppy's line starts with.
CASES = (('gain', 1, 172, (400, 400, 0), 'Yesterday, we had produced 4000 kgs'),
         ('loss', 2, 173, (0, 0, 400), 'Yesterday, we only produced 00 kgs'))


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
    return log.read_text(encoding='latin-1') if log.is_file() else ''


def check_release(engine, data, out, release):
    prefix, size, save_row, load_row, yesterday = RELEASES[release]
    save = click(160, 163) + click(35, 176) + click(160, save_row) + click(160, 163)
    run(engine, data, out / 'new', save, {}, release)
    start = out / 'new' / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed = start.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - size
    body[base + DUNCAN:base + DUNCAN + 4] = body[base + 4:base + 8]  # Duncan beside Paul
    struct.pack_into('<H', body, base + 0xa0, 500)
    struct.pack_into('<H', body, base + yesterday, 100)
    seeds = {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))}
    failures = []
    for name, days, condition, words, line in CASES:
        away = out / name
        script = (click(160, 163) + click(35, 176) + click(160, load_row) + click(160, 163)
                  + click(160, 163) + click(160, 163) + 'periods %d\nwait 1000\n' % (16 * days)
                  # Duncan's row, then a click for each of his lines.
                  + click(160, ROW[release]) + click(160, 60) * 7 + 'checkpoint after\n'
                  + click(160, 163) + click(35, 176) + click(160, save_row) + click(160, 171))
        log = run(engine, data, away, script, seeds, release)
        said = [text for number, text in re.findall(r'condition (\d+), sentence \d+, [^"]*"([^"]*)', log)
                if int(number) == condition]
        if not said:
            failures.append('after %d day(s) Duncan does not report the %s (see %s)' % (days, name, away))
        elif release == 'floppy' and not said[0].startswith(line):
            failures.append('the report of the %s reads %r, not %r (see %s)' % (name, said[0], line, away))
        saved = away / 'saves' / (prefix + '2.SAV')
        if not saved.is_file():
            failures.append('the game was not saved after %d day(s) (see %s)' % (days, away))
            continue
        after = dune_save_patch.unpack(saved.read_bytes())
        kept = tuple(struct.unpack_from('<H', after, len(after) - size + offset)[0] for offset in (0xae, 0xb0, 0xb2))
        if kept != words:
            failures.append('after %d day(s) ds:ae, b0, b2 are %s, not %s (see %s)' % (days, kept, words, away))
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
    failures = []
    for release, data in releases:
        failures += ['%s: %s' % (release, f)
                     for f in check_release(engine, data.resolve(strict=True), out / release, release)]
    for failure in failures:
        print('FAIL spice report:', failure)
    if failures:
        return 1
    print('PASS spice report: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
