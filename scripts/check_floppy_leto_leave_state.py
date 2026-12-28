#!/usr/bin/env python3
"""Check one original new-game Leto departure and saved spoken-line flag."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from dune_save_patch import unpack

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / 'tests/regression/floppy-leto-blocked-leave.script'
INPUT_SHA = '17a60a38defead9be69cd846b642b7f183b5632ec47128194163fc53da228b0c'
INITIAL_SAVE_SHA = '3d8da8605fd4e62b14916a53eeed630dc604ed202f91bbfa8d0d255b55a8380d'
EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
OBSERVER_SHA = 'bb82d209e57645aa7360a453ee99306145f33387e3681b7a3217129f5d9c06c1'
FRAME_SHA = '3a7c7acc27a5d51cb8536f2fae6601a1737f0587b3720e1e85e23dd31938e6e1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit('FAIL ' + message)


def replay(engine, data, seed_dir, out):
    require(sha(seed_dir / 'DUNE21S1.SAV') == INITIAL_SAVE_SHA, 'initial Log 1 hash')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    for path in seed_dir.glob('*.SAV'):
        shutil.copyfile(path, out / 'saves' / path.name)
    shutil.copyfile(INPUT, out / 'input.script')
    config = out / 'config.ini'
    config.write_text(f'[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      f'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\n'
                      f'savepath={out / "saves"}\ndune_checkpoint_dir={out / "frames"}\n'
                      f'dune_input={out / "input.script"}\ngfx_mode=surfacesdl\n')
    shutil.copyfile(config, out / 'config-before.ini')
    meta = {'script': sha(out / 'input.script'), 'engine': sha(engine),
            'initial_save': sha(out / 'saves/DUNE21S1.SAV'), 'config': sha(config)}
    (out / 'prelaunch.json').write_text(json.dumps(meta, indent=2) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    for attempt in range(6):
        shutil.copyfile(out / 'config-before.ini', config)
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                 '--path=' + str(data), 'dune:dune'], cwd=out, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
        (out / f'runner-{attempt}.log').write_text(result.stdout)
        if not result.returncode or (out / 'saves/dune-ios.log').exists():
            break
        if 'SDL_BlitSurface failed' not in result.stdout:
            break
    (out / 'result.json').write_text(json.dumps({'exit_code': result.returncode, 'engine_after': sha(engine),
                                                 'saved': sha(out / 'saves/DUNE21S1.SAV')}, indent=2) + '\n')
    require(result.returncode == 0, f'engine exit {result.returncode}; see {out / f"runner-{attempt}.log"}')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--native-run', type=Path, required=True)
    ap.add_argument('--engine', type=Path, required=True)
    choice = ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--engine-run', type=Path)
    choice.add_argument('--out', type=Path)
    ap.add_argument('--data', type=Path, help='floppy game data, required with --out')
    ap.add_argument('--seed-dir', type=Path, help='original initial save slots, required with --out')
    a = ap.parse_args()
    require(sha(INPUT) == INPUT_SHA, 'checked-in input hash')
    native, engine = a.native_run.resolve(strict=True), a.engine.resolve(strict=True)
    if a.out:
        if not a.data or not a.seed_dir:
            ap.error('--out requires --data and --seed-dir')
        run = a.out.resolve()
        replay(engine, a.data.resolve(strict=True), a.seed_dir.resolve(strict=True), run)
    else:
        run = a.engine_run.resolve(strict=True)
    np = json.loads((native / 'prelaunch.json').read_text())
    nr = json.loads((native / 'result.json').read_text())
    ep = json.loads((run / 'prelaunch.json').read_text())
    er = json.loads((run / 'result.json').read_text())
    require(np['initial_save'] == ep['initial_save'] == INITIAL_SAVE_SHA, 'initial save-slot provenance')
    require(np['script'] == sha(native / 'input.script') == ep['script'] == sha(run / 'input.script') == INPUT_SHA,
            'identical input scripts')
    require(np['exe'] == sha(native / 'drive/DUNEPRG.EXE') == EXE_SHA and np['host'] == OBSERVER_SHA,
            'original executable or observer provenance')
    require(nr['exit_code'] == er['exit_code'] == 0, 'run completion')
    require(ep['engine'] == sha(engine) and er.get('engine_after', ep['engine']) == sha(engine), 'engine binary')
    require(ep['config'] == sha(run / 'config-before.ini'), 'engine launch configuration')
    nlog = (native / 'frames/autoplay.log').read_text()
    require('si=D179 id=28 sentence=31' in nlog and 'si=D179 sentence=31' in nlog,
            'original Leto departure selection')
    checkpoint = native / 'frames/leto-leave.ds.bin'
    state = checkpoint.read_bytes()
    require(sha(checkpoint) == FRAME_SHA and len(state) == 65536 and state[0x19] == 0,
            'original flag after Leto departure')
    elog = (run / 'saves/dune-ios.log').read_text()
    require('Dialogue: entry 400, condition 28, sentence 30, action 2' in elog
            and 'Room: the move is interrupted' in elog and 'Saves: DUNE21S1.SAV written' in elog,
            'engine Leto selection or save')
    nsave, esave = native / 'drive/DUNE21S1.SAV', run / 'saves/DUNE21S1.SAV'
    require(nr['saved'] == sha(nsave) and er['saved'] == sha(esave), 'recorded save hashes')
    original, actual = unpack(nsave.read_bytes()), unpack(esave.read_bytes())
    require(len(original) == len(actual) == 22051, 'saved game length')
    expected, seen = original[-4718 + 0x19], actual[-4718 + 0x19]
    require(expected == 0 and seen == expected, f'saved spoken-line flag: original {expected}, engine {seen}')
    print('PASS floppy new-game Leto departure and saved spoken-line flag')
    print('LIMIT: one original run; other saved bytes, timing, multi-page lines and editions remain unverified')


if __name__ == '__main__':
    main()
