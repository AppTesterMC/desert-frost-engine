#!/usr/bin/env python3
"""Check the observed floppy full-party departure, not whole-campaign parity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SEED_SHA = '93fde865987e7d90fc6701d3cba6c716f7747970609830ce0c38e4eab32b86ef'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--input-save', type=Path, required=True)
    parser.add_argument('--out-root', type=Path, required=True)
    args = parser.parse_args()
    engine, data, seed = (p.resolve(strict=True) for p in (args.engine, args.game_data, args.input_save))
    if sha(seed) != SEED_SHA:
        parser.error('input-save does not match the retained original chapter-22 seed')
    args.out_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='full-party-departure-', dir=args.out_root)).resolve()
    (run / 'saves').mkdir()
    (run / 'frames').mkdir()
    shutil.copyfile(seed, run / 'saves/DUNE21S1.SAV')
    script = ROOT / 'tests/regression/floppy-full-party-companion.script'
    config = run / 'game.ini'
    config.write_text('[scummvm]\ndune_intro_start=99\ndune_floppy_start=99\ndune_no_music=1\n'
                      'dune_room_scans=1\ndune_scene_scripts=1\ndune_rng_seed=1\ndune_real_time=true\n'
                      'savepath=' + str(run / 'saves') + '\ndune_checkpoint_dir=' + str(run / 'frames') +
                      '\ndune_input=' + str(script) + '\n')
    (run / 'prelaunch.json').write_text(json.dumps({'engine_sha256': sha(engine), 'input_sha256': sha(script),
                                                    'seed_sha256': sha(seed)}, indent=2))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (run / 'stdout.log').open('w') as stream:
        proc = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surface', '--no-fullscreen',
                               '--path=' + str(data), 'dune'], cwd=run, env=env,
                              stdout=stream, stderr=subprocess.STDOUT, timeout=160)
    logpath = run / 'saves/dune-ios.log'
    log = logpath.read_text() if logpath.exists() else ''
    # Native trace selects 344 in response to dismissing Stilgar at close;
    # separate input timing and RNG remain unmatched.
    required = ('Talk command: STOP TALKING', 'Talk: character 5 goes home',
                'Room: character 5 speaks on entry',
                'condition 344, sentence 102, action 0', 'checkpoint c22-05-hall')
    close = log.find(required[0])
    if close < 0 or 'Talk: character 5 goes home' in log[:close]:
        raise SystemExit(f'FAIL full-party departure: companion left before the talk closed; evidence: {run}')
    previous = -1
    for item in required:
        found = log.find(item, previous + 1)
        if found < 0:
            raise SystemExit(f'FAIL full-party departure: missing or out-of-order {item!r}; evidence: {run}')
        previous = found
    if proc.returncode or not (run / 'frames/c22-05-hall.png').is_file():
        raise SystemExit(f'FAIL full-party departure: process or room checkpoint; evidence: {run}')
    print(f'PASS full-party departure: original observed reaction selected on close; evidence: {run}')


if __name__ == '__main__':
    main()
