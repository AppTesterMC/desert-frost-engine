#!/usr/bin/env python3
"""Check that the day's smuggler restock leaves the word at ds:0 alone.

Both DOS programs draw the refills from their raw generator, which is not
saved (CD seg000:1ca6 calls e3cc on ds:d826; floppy CS:1fe9 calls dec1), so
the rolling random word at ds:0 stays as it was. The engine headless with
dune_story_setup=restock marks ds:0 with 0x5678, empties every smugglers'
record with all its prices asking for a refill, runs the restock and logs the
word. check_floppy_smuggler_restock.py compares the routine itself with the
floppy's code.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--floppy-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--out', type=Path, required=True, help='a new folder')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    failed = 0
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    for release, data in (('floppy', args.floppy_data), ('cd', args.cd_data)):
        run = out / release
        (run / 'saves').mkdir(parents=True)
        (run / 'input.script').write_text('wait 4000\nquit\n')
        (run / 'game.ini').write_text('[scummvm]\ndune_story_setup=restock\ndune_rng_seed=1\ndune_floppy_start=99\n'
                                      'dune_intro_start=99\ndune_skip_cd_story=1\ndune_no_music=1\nsavepath=' + str(run / 'saves') + '\n'
                                      'dune_input=' + str(run / 'input.script') + '\n')
        log_path = run / 'saves' / 'dune-ios.log'
        for attempt in range(5):
            with (run / 'stdout.log').open('w') as stream:
                result = subprocess.run([str(args.engine.resolve()), '-c', str(run / 'game.ini'),
                                         '--gfx-mode=surfacesdl', '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                        cwd=run, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
            if result.returncode == 0 or log_path.is_file():
                break
        for audio in run.rglob('audio.raw'):
            audio.unlink()
        log = log_path.read_text(errors='replace') if log_path.is_file() else ''
        line = next((l for l in log.splitlines() if l.startswith('Story setup: restock: ')), '')
        items = int(line.split(', ')[1].split()[0]) if line else 0
        if result.returncode or not items or not line.endswith('ds:0 5678'):
            failed += 1
            print('FAIL smuggler restock %s: engine exit %d, "%s"; artifacts: %s' % (release, result.returncode, line, run),
                  file=sys.stderr)
        else:
            print('PASS smuggler restock %s: %d item(s) refilled, ds:0 unchanged' % (release, items))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
