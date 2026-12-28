#!/usr/bin/env python3
"""Compare a bounded Duncan room-leave replay with a retained original run.

This checks condition 208 and one saved data-segment byte. It does not claim
complete save parity, all room-leave dialogue, or timing/RNG equivalence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from dune_save_patch import unpack

ROOT = Path(__file__).resolve().parent.parent
INPUTS = {
    'stop': ('floppy-duncan-blocked-leave.script', '8489d52cc82c93ae40866a6b00e79c3112845d78ab90c5c2da336fc1413efe15'),
    'next': ('floppy-duncan-blocked-leave-next.script', 'a8d4ebb1a263771464fbfe279a0401376d80db9335561c79dbeffdca7adb8953'),
}
SEED_SHA = '7cf53eaebc92bc8c00c80fc2327f7175949903c21d2524c89fc0570baf39a1c5'
EXE_SHA = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
OBSERVER_SHA = 'bb82d209e57645aa7360a453ee99306145f33387e3681b7a3217129f5d9c06c1'
CHECKPOINTS = {
    'stop': {'leave-one': ('a26d1c95e69af7011c3305fe992ecd547f1a920d29415de3fd1297938df4ed0e', 0),
             'leave-two': ('54d28ed718d2c6b8353b21ffaaaacb2109833442797361102039360d9e6b7645', 0)},
    'next': {'leave-one': ('a26d1c95e69af7011c3305fe992ecd547f1a920d29415de3fd1297938df4ed0e', 0),
             'next-line': ('43c12916a21f0fa48e1c0d6ff419120b3a11f660d6eb758ce84eb14382a9cdf9', 255)},
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit('FAIL ' + message)


def replay(engine, data, seed, out, input_path):
    require(sha(seed) == SEED_SHA, 'original start save hash')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    shutil.copyfile(seed, out / 'saves/DUNE21S1.SAV')
    shutil.copyfile(input_path, out / 'input.script')
    config = out / 'config.ini'
    config.write_text(f'[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      f'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\n'
                      f'savepath={out / "saves"}\ndune_checkpoint_dir={out / "frames"}\n'
                      f'dune_input={out / "input.script"}\ngfx_mode=surfacesdl\n')
    shutil.copyfile(config, out / 'config-before.ini')
    pre = {'seed': sha(seed), 'script': sha(out / 'input.script'), 'engine': sha(engine), 'config': sha(config)}
    (out / 'prelaunch.json').write_text(json.dumps(pre, indent=2) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    for attempt in range(6):
        shutil.copyfile(out / 'config-before.ini', config)
        result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl', '--no-fullscreen',
                                 '--path=' + str(data), 'dune:dune'], cwd=out, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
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
    ap.add_argument('--native-run', type=Path, required=True, help='retained original observer run')
    ap.add_argument('--engine', type=Path, required=True)
    ap.add_argument('--scenario', choices=tuple(INPUTS), default='stop', help='stop talking or advance to the next line')
    choice = ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--engine-run', type=Path, help='existing engine run')
    choice.add_argument('--out', type=Path, help='new engine replay directory')
    ap.add_argument('--data', type=Path, help='original floppy game data, required with --out')
    ap.add_argument('--seed', type=Path, help='retained original start save, required with --out')
    a = ap.parse_args()
    input_name, input_sha = INPUTS[a.scenario]
    input_path = ROOT / 'tests/regression' / input_name
    require(sha(input_path) == input_sha, 'checked-in input hash')
    native, engine = a.native_run.resolve(strict=True), a.engine.resolve(strict=True)
    if a.out:
        if not a.data or not a.seed:
            ap.error('--out requires --data and --seed')
        run = a.out.resolve()
        replay(engine, a.data.resolve(strict=True), a.seed.resolve(strict=True), run, input_path)
    else:
        run = a.engine_run.resolve(strict=True)
    npre = json.loads((native / 'prelaunch.json').read_text())
    nresult = json.loads((native / 'result.json').read_text())
    epre = json.loads((run / 'prelaunch.json').read_text())
    eresult = json.loads((run / 'result.json').read_text())
    require(npre['seed'] == epre['seed'] == SEED_SHA, 'starting save provenance')
    require(npre['script'] == sha(native / 'input.script') == epre['script'] == sha(run / 'input.script') == input_sha,
            'identical input scripts')
    require(npre['exe'] == sha(native / 'drive/DUNEPRG.EXE') == EXE_SHA and npre['host'] == OBSERVER_SHA,
            'original executable or observer provenance')
    require(nresult['exit_code'] == eresult['exit_code'] == 0, 'run completion')
    require(epre['engine'] == sha(engine) and eresult.get('engine_after', epre['engine']) == sha(engine),
            'engine binary provenance')
    require(epre['config'] == sha(run / 'config-before.ini'), 'engine launch configuration')
    nlog = (native / 'frames/autoplay.log').read_text().split('checkpoint restored-room', 1)[1]
    protests = 2 if a.scenario == 'stop' else 1
    require(nlog.count('id=208 sentence=259') == protests and nlog.count('si=D595 sentence=259') == protests,
            'original departure-protest selections')
    if a.scenario == 'next':
        require('id=151 sentence=195' in nlog and 'si=D487 sentence=195' in nlog,
                'original next dialogue selection')
    for name, (digest, expected_byte) in CHECKPOINTS[a.scenario].items():
        path = native / 'frames' / (name + '.ds.bin')
        data = path.read_bytes()
        require(sha(path) == digest and len(data) == 65536 and data[0x19] == expected_byte,
                f'original {name} spoken-line flag')
    elog = (run / 'saves/dune-ios.log').read_text()
    require(elog.count('Dialogue: entry 1452, condition 208, sentence 258, action 2') == protests
            and elog.count('Room: the move is interrupted') == protests
            and 'Saves: DUNE21S1.SAV written' in elog, 'engine protest selections or save')
    if a.scenario == 'next':
        require('Dialogue: entry 1182, condition 151, sentence 194, action 0' in elog,
                'engine next dialogue selection')
    nsave, esave = native / 'drive/DUNE21S1.SAV', run / 'saves/DUNE21S1.SAV'
    require(nresult['saved'] == sha(nsave) and eresult['saved'] == sha(esave), 'recorded save hashes')
    original, actual = unpack(nsave.read_bytes()), unpack(esave.read_bytes())
    require(len(original) == len(actual) == 22051, 'saved game length')
    expected, seen = original[-4718 + 0x19], actual[-4718 + 0x19]
    require(expected == (0 if a.scenario == 'stop' else 255) and seen == expected,
            f'saved spoken-line flag: original {expected}, engine {seen}')
    print(f'PASS floppy Duncan blocked-departure {a.scenario} lines and saved spoken-line flag')
    print('LIMIT: one retained original-save scenario; other fields, speakers, timing and editions remain unverified')


if __name__ == '__main__':
    main()
