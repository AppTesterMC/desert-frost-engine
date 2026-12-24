#!/usr/bin/env python3
"""Check that the campaign bot plays the Amiga release as it did before.

The DOS releases take a freed troop out of the game when a ninth Fremen troop
arrives, so the bot gives such troops a job before it fills their place. The
Amiga has no such rule in the engine. The expected ending is the one of the
engine before the bot learned the DOS rule, for the seed where the
call-back changed the run most. It is a regression pin of the engine's own
play, not a fact about the original: a later change to the Amiga's rules or to
the bot may move it.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

SEED = 4
ENDING = ('Speedrun: day 65 22:30, phase 0x50, charisma 146, rallied 47, stage 1: step 46 OK: '
          'no more Harkonnen fortresses (22 won by the bot)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='folder of the Amiga files')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_speedrun=campaign\ndune_rng_seed=' + str(SEED) +
                      '\ndune_no_music=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_skip_cd_story=1\nsavepath=' + str(out / 'saves') + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (out / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                 '--path=' + str(data), 'dune'],
                                cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=600)
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log_path = out / 'saves' / 'dune-ios.log'
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    ended = [line for line in log.splitlines() if 'step 46' in line or 'BLOCKED' in line]
    if result.returncode or not any(ENDING in line for line in ended):
        last = ended[-1].strip() if ended else 'no ending in the log'
        print(f'FAIL amiga-campaign-bot: engine exit {result.returncode}; {last}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS amiga-campaign-bot: seed {SEED} ends as it did before the DOS rule; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
