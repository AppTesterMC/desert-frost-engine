#!/usr/bin/env python3
"""Check the glances before an absent sender's dream, and the dream that comes
at once in a battle, on either DOS release.

While the room waits and a message's sender is not there, the original's idle
tick (CD seg000:2b2a-2b9e, floppy CS:2e15-2e89) runs driver effect 0x28 from
0x32 to 0x96 ticks (four passes of 2x2 blocks) and effect 0x26 from 0xfa to
0x15e ticks (2x2, 4x4, 4x4, 2x2), and the dream comes at 0x1c2. In a battle
(ds:2b) there is no glance: the dream comes at 0x32 ticks (CD 2b70-2b75,
floppy 2e5b-2e60).

The engine waits in its throne room with such a message queued
(dune_story_setup=vision-idle-input-edges), in real time with its movie
recording on. Every picture of a glance must be what the driver's loop can
show (scripts/check_dos_dream_mosaic.py has it written out), the view and the
panel otherwise unchanged. With ds:2b set (vision-idle-battle, a constructed
state) the dream must be up within a second and no glance run.

--data takes the CD folder or a floppy folder.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from check_dos_dream_mosaic import place, rgb

GLANCES = {'fine': (2, 2, 2, 2), 'medium': (2, 4, 4, 2)}


def run(engine, data, out, setup, script):
    for folder in ('saves', 'frames', 'movie'):
        (out / folder).mkdir(parents=True)
    (out / 'input.script').write_text(script)
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\n'
                      f'dune_real_time=true\ndune_story_setup={setup}\n'
                      f'savepath={out}/saves\ndune_checkpoint_dir={out}/frames\n'
                      f'dune_record={out}/movie\ndune_input={out}/input.script\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log = out / 'saves/dune-ios.log'
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', f'--path={data}', 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode == 0 or log.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    return result.returncode, log.read_text(errors='replace') if log.is_file() else ''


def check_glance(frames, sizes):
    view = rgb(frames[0])
    if (rgb(frames[-1])[:200] != view).any():
        return 'the view is not back after it'
    number, moved = 0, 0
    for index, path in enumerate(frames[1:-1], 1):
        frame = rgb(path)
        if (frame[152:] != view[152:]).any():
            return f'picture {index}: the panel changed'
        number = place(frame[:152], view[:152], view[:152], number, sizes, len(sizes) + 1)
        if number is None:
            return f'picture {index} of {len(frames) - 2} ({path.name}) is no state of the driver\'s loop'
        moved = max(moved, int((frame[:152] != view[:152]).any(axis=2).sum()))
    if moved < 1000:
        return 'the view never changed'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    release = 'CD' if (data / 'DNCDPRG.EXE').is_file() else 'floppy'
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    wrong, counts = [], []

    code, log = run(engine, data, out / 'absent', 'vision-idle-input-edges', 'wait 3500\ncheckpoint after\nquit\n')
    if code:
        wrong.append(f'engine exit {code}')
    order = [f'Vision: {release} fine glance begins', f'Vision: {release} glance ends',
             f'Vision: {release} medium glance begins', f'Vision: {release} glance ends',
             'Vision: message 0x201 (dream)']
    position = 0
    for line in order:
        found = log.find(line, position)
        if found < 0:
            wrong.append(f'missing or out of order: {line}')
            break
        position = found + len(line)
    movie = sorted((out / 'absent/movie').glob('*.bmp'))
    marks = [i for i, path in enumerate(movie) if path.name.endswith('-d00001.bmp')]
    if len(marks) < 4:
        wrong.append(f'{len(marks)} marks in the movie, at least 4 expected')
    else:
        for (name, sizes), first, last in zip(GLANCES.items(), marks[0:4:2], marks[1:4:2]):
            problem = check_glance(movie[first:last + 1], sizes)
            counts.append(last - first - 1)
            if problem:
                wrong.append(f'{name} glance: {problem}')

    code, log = run(engine, data, out / 'battle', 'vision-idle-battle', 'wait 1000\ncheckpoint soon\nquit\n')
    if code:
        wrong.append(f'engine exit {code} (battle)')
    dream, checkpoint = log.find('Vision: message 0x201 (dream)'), log.find('checkpoint soon')
    if dream < 0 or checkpoint < 0 or dream > checkpoint:
        wrong.append('in a battle the dream did not come within a second')
    if 'glance begins' in log:
        wrong.append('in a battle a glance ran')

    if wrong:
        print(f'FAIL vision glance ({release}): ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS vision glance ({release}): {counts[0]} pictures of the fine and {counts[1]} of the medium glance, '
          f'each a state of the driver\'s loop, and in a battle the dream at once; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
