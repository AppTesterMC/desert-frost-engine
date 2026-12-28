#!/usr/bin/env python3
"""Check the floppy post-cure COMM writer using a staged original save.

The duplicate case is constructed from that save. This is not a full campaign
or a complete comparison of all state changes with the original game.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess

from dune_save_patch import pack, unpack

ROOT = Path(__file__).resolve().parent.parent
SEED_SHA256 = '6674c325c8b8686854af8b9bd29e41d364e09c44023de5ee6055c8322bc242da'
SCRIPT = ROOT / 'tests/regression/floppy-comm-postcure.script'
EXPECTED_QUEUE = [0x018b, 0x028b, 0x068b, 0x0b8b, 0x038b, 0x2b0a]


def fields(save):
    body = unpack(save)
    if len(body) < 4718:
        raise ValueError('save is too short to contain the floppy data segment')
    ds = body[-4718:]
    count = ds[0xc8]
    if count > 10:
        raise ValueError('invalid COMM queue length')
    return (ds[0x2a], ds[0x11c1], count, ds[0xc9],
            [struct.unpack_from('<H', ds, 0x1177 + 2 * i)[0] for i in range(count)])


def run_case(name, seed, engine, data, out):
    case = out / name
    case.mkdir()
    saves = case / 'saves'
    saves.mkdir()
    (case / 'frames').mkdir()
    if name == 'duplicate':
        body = unpack(seed)
        base = len(body) - 4718
        body[base + 0xc8] = 6
        body[base + 0xc9] = 1
        struct.pack_into('<H', body, base + 0x1177 + 2 * 5, 0x2b0a)
        seed = pack(body, seed)
    (saves / 'DUNE21S1.SAV').write_bytes(seed)
    script = SCRIPT.read_text()
    if not script.endswith('quit\n'):
        raise ValueError('unexpected input script ending')
    script = script[:-len('quit\n')] + (
        'click left 35 176\nwait 3000\nclick left 160 179\nwait 2000\n'
        'click left 160 163\nwait 3000\ncheckpoint saved-after-cure\nquit\n')
    (case / 'input.script').write_text(script)
    config = case / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_no_music=1\ndune_intro_start=99\ndune_floppy_start=99\n'
                      'dune_rng_seed=1\ndune_real_time=true\n'
                      f'dune_checkpoint_dir={case / "frames"}\nsavepath={saves}\n'
                      f'dune_input={case / "input.script"}\ngfx_mode=surfacesdl\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy',
               SDL_RENDER_DRIVER='software')
    command = [str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
               '--no-fullscreen', '--path=' + str(data), 'dune:dune']
    for attempt in range(6):
        result = subprocess.run(command, cwd=case, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=180)
        (case / f'stdout-{attempt}.log').write_text(result.stdout)
        if not result.returncode or (saves / 'dune-ios.log').exists():
            break
        if 'SDL_BlitSurface failed' not in result.stdout:
            break
    if result.returncode:
        raise RuntimeError(f'{name}: engine exited {result.returncode}; see {case}')
    log = (saves / 'dune-ios.log').read_text()
    for token in ('condition 504, sentence 233, action 12',
                  'Story: chapter -> phase 0x64', 'Saves: DUNE21S1.SAV written'):
        if token not in log:
            raise AssertionError(f'{name}: missing {token!r} in game log')
    actual = fields((saves / 'DUNE21S1.SAV').read_bytes())
    expected = (0x64, 43, 6, 1, EXPECTED_QUEUE)
    if actual != expected:
        raise AssertionError(f'{name}: saved state {actual!r}, expected {expected!r}')
    print(f'PASS {name}: phase 0x64, variant 43, six messages, one unread')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='floppy game data')
    parser.add_argument('--save', type=Path, required=True, help='staged post-cure floppy save')
    parser.add_argument('--out', type=Path, required=True, help='new output directory')
    parser.add_argument('--case', choices=('fresh', 'duplicate', 'both'), default='both')
    args = parser.parse_args()
    seed = args.save.read_bytes()
    if hashlib.sha256(seed).hexdigest() != SEED_SHA256:
        raise SystemExit('save does not match the retained staged original fixture')
    if fields(seed) != (0x60, 40, 5, 0, EXPECTED_QUEUE[:-1]):
        raise SystemExit('unexpected staged save state')
    engine, data, out = args.engine.resolve(strict=True), args.data.resolve(strict=True), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for name in (('fresh', 'duplicate') if args.case == 'both' else (args.case,)):
        run_case(name, seed, engine, data, out)


if __name__ == '__main__':
    main()
