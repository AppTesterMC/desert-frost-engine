#!/usr/bin/env python3
"""Compare a staged floppy COMM redraw and re-entry to retained native data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SEED = '528d3ae30e85fae07fd57ad5f4917a21ad3edd22977ac6b80423dfd243be27c7'
INPUT = 'e7dbec45436454a0aa52b8256585a5d04fe3411a10d54378b9fc1dc2ad3239dd'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('engine', 'game-data', 'native-reference', 'out-root'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    engine, data, native = (p.resolve(strict=True) for p in (a.engine, a.game_data, a.native_reference))
    seed = native / 'drive/DUNE21S1.SAV'
    script = ROOT / 'tests/regression/floppy-shipment-comm-reentry.script'
    if sha(seed) != SEED or sha(script) != INPUT or sha(native / 'input.script') != INPUT:
        ap.error('native staged seed or paired input does not match the retained reference')
    # Read-only native checkpoint snapshots: only Duncan's room was staged.
    names = ('c22-03-accept', 'finished-in-comm', 'waited-in-comm', 'left-comm', 'returned-to-comm')
    expected = ((8, 54, 0), (8, 54, 0), (8, 54, 0), (12, 54, 0), (8, 0, 54))
    for name, row in zip(names, expected):
        raw = (native / 'frames' / (name + '.ds.bin')).read_bytes()
        actual = (raw[11], int.from_bytes(raw[0xa0:0xa2], 'little'), int.from_bytes(raw[0x1170:0x1172], 'little'))
        if actual != row:
            raise SystemExit(f'FAIL native reference {name}: {actual} != {row}')
    trace = (native / 'frames/autoplay.log').read_text()
    if sum('ip=2878 ' in line for line in trace.splitlines()) != 1:
        raise SystemExit('FAIL native reference: expected exactly one shipment call')
    a.out_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='shipment-comm-reentry-', dir=a.out_root)).resolve()
    (run / 'saves').mkdir(); (run / 'frames').mkdir()
    shutil.copyfile(seed, run / 'saves/DUNE21S1.SAV')
    ini = run / 'game.ini'
    ini.write_text('[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n'
                   'dune_rng_seed=1\ndune_no_music=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                   f'savepath={run / "saves"}\ndune_checkpoint_dir={run / "frames"}\ndune_input={script}\n')
    (run / 'prelaunch.json').write_text(json.dumps({'binary_sha256': sha(engine), 'seed_sha256': sha(seed),
                                                    'input_sha256': sha(script)}, indent=2))
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (run / 'console.log').open('w') as stream:
        p = subprocess.run([str(engine), '-c', str(ini), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=' + str(data), 'dune'], cwd=run, env=env, stdout=stream,
                           stderr=subprocess.STDOUT, timeout=180)
    log = (run / 'saves/dune-ios.log').read_text()
    lines = log.splitlines()
    ships = [i for i, line in enumerate(lines) if 'Shipments: shipped ' in line]
    left = next((i for i, line in enumerate(lines) if 'checkpoint left-comm' in line), -1)
    returned = next((i for i, line in enumerate(lines) if 'checkpoint returned-to-comm' in line), -1)
    if p.returncode or len(ships) != 1 or left < 0 or returned < 0 or not left < ships[0] < returned or 'shipped 540 kg' not in lines[ships[0]]:
        raise SystemExit(f'FAIL COMM re-entry: shipment count/order does not match native; evidence: {run}')
    print(f'PASS COMM re-entry: one 540 kg shipment after leaving and returning; evidence: {run}')


if __name__ == '__main__':
    main()
