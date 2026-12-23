#!/usr/bin/env python3
"""Check a staged first-shipment map escape using a privately supplied save."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from dune_save_patch import unpack

ROOT = Path(__file__).resolve().parents[1]
SEED_SHA256 = '214b2d1e367db8ea149ea5f753e61137ce3805a7870f8de6f27ae2dfed79ddaa'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('engine', 'game-data', 'seed', 'out'):
        ap.add_argument('--' + name, type=Path, required=True)
    ap.add_argument('--scenario', choices=('indoor', 'desert'), default='indoor')
    a = ap.parse_args()
    engine, data, seed = (p.resolve(strict=True) for p in (a.engine, a.game_data, a.seed))
    if sha(seed) != SEED_SHA256:
        ap.error('seed is not the retained staged reproduction save')
    script = ROOT / ('tests/regression/floppy-shipment-map-escape.script' if a.scenario == 'indoor'
                     else 'tests/regression/floppy-shipment-map-desert.script')
    before = {'engine': sha(engine), 'seed': sha(seed), 'script': sha(script)}
    run = a.out.resolve()
    run.mkdir(parents=True, exist_ok=False)
    (run / 'saves').mkdir()
    (run / 'frames').mkdir()
    shutil.copyfile(seed, run / 'saves/DUNE21S1.SAV')
    (run / 'prelaunch.json').write_text(json.dumps(before, indent=2) + '\n')
    ini = run / 'game.ini'
    ini.write_text('[scummvm]\ndune_room_scans=1\ndune_rng_seed=1\ndune_no_music=1\n'
                   f'savepath={run / "saves"}\ndune_checkpoint_dir={run / "frames"}\ndune_input={script}\n')
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software')
    for attempt in range(1, 7):
        with (run / f'console-{attempt}.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(ini), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                     '--path=' + str(data), 'dune:dune'], cwd=run, env=env,
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=180)
        if (run / 'saves/dune-ios.log').exists():
            break
    log = (run / 'saves/dune-ios.log').read_text(errors='replace')
    required = (('Shipments: shipped 10780 kg', 'checkpoint first-shipment',
                 'Room: the move is interrupted', 'checkpoint blocked-exit',
                 'Map: place 11 (Carthag-Timin) selected', 'checkpoint selected-place',
                 'checkpoint attempted-worm') if a.scenario == 'indoor' else
                ('checkpoint desert', 'Map: place 11 (Carthag-Timin) selected',
                 'checkpoint selected', 'Map command: GO THERE RIDING A WORM',
                 'Travel: riding a worm to 11', 'checkpoint worm-attempt'))
    missing = [line for line in required if line not in log]
    if result.returncode or missing or before != {'engine': sha(engine), 'seed': sha(seed), 'script': sha(script)}:
        raise SystemExit(f'FAIL: incomplete or changed input; missing {missing}; evidence: {run}')
    if a.scenario == 'indoor' and ('Map command: GO THERE RIDING A WORM' in log or 'Travel: riding a worm to' in log):
        raise SystemExit(f'FAIL: worm travel was available inside COMM; evidence: {run}')
    if a.scenario == 'indoor':
        save = run / 'saves/DUNE21S2.SAV'
        if not save.is_file() or 'Saves: DUNE21S2.SAV written' not in log or 'checkpoint saved-after-attempt' not in log:
            raise SystemExit(f'FAIL: post-attempt save missing; evidence: {run}')
        body = unpack(save.read_bytes())
        stock = int.from_bytes(body[-4718 + 0xa0:-4718 + 0xa2], 'little')
        if log.count('Shipments: shipped ') != 1 or stock != 0:
            raise SystemExit(f'FAIL: expected one shipment and zero stock saved; stock={stock}; evidence: {run}')
    print(f'PASS: {a.scenario} worm map control; evidence: {run}')
    print('LIMITS: staged floppy save and one selected destination; not a natural original-game replay')


if __name__ == '__main__':
    main()
