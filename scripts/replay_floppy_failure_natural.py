#!/usr/bin/env python3
"""Replay the retained natural-save Emperor-failure input without video."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / 'tests/regression/floppy-emperor-natural-wait.script'
SEED_SHA = '35bc7e21e5d3f4c25c1220721076b33e6c1bf99e82d67d2d6e884c01b0e5b67d'
INPUT_SHA = '8aa0178ba68bf4cc9bd370646d09a5c1a73bc2e84a49af09ca75ce8be241a6a9'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--engine', type=Path, required=True)
    ap.add_argument('--data', type=Path, required=True)
    ap.add_argument('--seed', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True, help='new evidence directory')
    a = ap.parse_args()
    engine, data, seed, out = (a.engine.resolve(strict=True), a.data.resolve(strict=True),
                               a.seed.resolve(strict=True), a.out.resolve())
    if sha(seed) != SEED_SHA or sha(INPUT) != INPUT_SHA:
        raise SystemExit('unexpected original save or replay input hash')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    shutil.copyfile(seed, out / 'saves/DUNE21S1.SAV')
    shutil.copyfile(INPUT, out / 'input.script')
    config = out / 'game.ini'
    config.write_text(f'[scummvm]\nsavepath={out / "saves"}\ndune_input={out / "input.script"}\n'
                      f'dune_checkpoint_dir={out / "frames"}\ndune_rng_seed=1\ndune_real_time=true\n'
                      'dune_no_music=true\ndune_floppy_start=99\ndune_intro_start=99\n')
    shutil.copyfile(config, out / 'config-before.ini')
    (out / 'prelaunch.json').write_text(json.dumps({
        'seed': sha(seed), 'engine': sha(engine), 'script': sha(out / 'input.script'),
        'original_script': INPUT_SHA, 'config': sha(config),
        'scope': 'Original campaign save and recorded inputs; no forced periods; runtime and RNG unsynchronized',
    }, indent=2) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (out / 'runner.log').open('w') as log:
        p = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                            '--path=' + str(data), 'dune:dune'], cwd=out, env=env,
                           stdout=log, stderr=subprocess.STDOUT, timeout=220)
    (out / 'result.json').write_text(json.dumps({'exit_code': p.returncode,
                                                 'engine_after': sha(engine)}, indent=2) + '\n')
    print(f'engine replay exit: {p.returncode}; evidence: {out}')
    raise SystemExit(p.returncode)


if __name__ == '__main__':
    main()
