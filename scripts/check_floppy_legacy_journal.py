#!/usr/bin/env python3
"""Check explicit recovery of a known older-engine floppy journal."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'scripts'))
from dune_save_patch import unpack

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--binary', required=True, type=Path)
parser.add_argument('--data', required=True, type=Path)
parser.add_argument('--legacy-save', required=True, type=Path)
parser.add_argument('--load-script', required=True, type=Path)
parser.add_argument('--out', required=True, type=Path)
args = parser.parse_args()
binary, data = args.binary.resolve(strict=True), args.data.resolve(strict=True)
seed = args.legacy_save.read_bytes()
if hashlib.sha256(seed).hexdigest() != 'e609a2b35b097502dbb43355b2cda7ad78359c66649dd236921d03e6671ea6d7':
    raise SystemExit('legacy save hash does not match the retained reference')
loader = args.load_script.read_text()
if 'checkpoint ch16-00-loaded' not in loader:
    raise SystemExit('load script is missing the expected checkpoint')
pre = 'wait 6000\n' + loader.split('checkpoint ch16-00-loaded')[0] + 'checkpoint loaded\n'
save = 'click left 160 179\nwait 1600\nclick left 160 163\nwait 2500\ncheckpoint actual-save\nquit\n'
out = args.out.resolve()
out.mkdir(exist_ok=False)
binary_hash = hashlib.sha256(binary.read_bytes()).hexdigest()

def run(recover):
    folder = out / ('recovery' if recover else 'default')
    saves, frames = folder / 'saves', folder / 'frames'
    saves.mkdir(parents=True)
    frames.mkdir()
    (saves / 'DUNE21S1.SAV').write_bytes(seed)
    (folder / 'input.script').write_text(pre + save)
    (folder / 'game.ini').write_text('[scummvm]\ndune_input=' + str(folder / 'input.script') + '\nsavepath=' + str(saves) + '\ndune_checkpoint_dir=' + str(frames) + '\ndune_rng_seed=1\ndune_no_music=1\n' + ('dune_recover_legacy_journal=true\n' if recover else ''))
    for attempt in range(5):
        launch = folder / f'stdout-{attempt}.log'
        with launch.open('w') as log:
            proc = subprocess.run([binary, '-c', folder / 'game.ini', '--gfx-mode=surfacesdl', '--no-fullscreen', '--path=' + str(data), 'dune:dune'], cwd=folder, env=dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software'), stdout=log, stderr=subprocess.STDOUT, timeout=195)
        if proc.returncode == 0:
            break
        if 'SDL_BlitSurface failed: Parameter' not in launch.read_text() or (saves / 'dune-ios.log').exists():
            raise RuntimeError(f'{folder.name}: process exited {proc.returncode}')
    if proc.returncode:
        raise RuntimeError(f'{folder.name}: SDL startup repeatedly failed')
    log = (saves / 'dune-ios.log').read_text()
    assert 'Saves: slot 0 loaded' in log and 'Saves: DUNE21S1.SAV written' in log
    assert ('recovering an empty floppy journal' in log) == recover
    body = unpack((saves / 'DUNE21S1.SAV').read_bytes())
    cursor = int.from_bytes(body[-4718 + 0x11ca:-4718 + 0x11cc], 'little')
    count = (cursor - 0xaf) // 2
    words = [int.from_bytes(body[0x317f + 2*i:0x3181 + 2*i], 'little') for i in range(count)]
    assert words == ([33870, 33871, 72, 33872] if recover else []), (folder.name, words)
    return folder.name, words

with ThreadPoolExecutor(max_workers=2) as pool:
    results = dict(pool.map(run, (False, True)))
assert hashlib.sha256(binary.read_bytes()).hexdigest() == binary_hash
print('PASS: default preserves empty journal; opt-in recovers four staged entries', results)
