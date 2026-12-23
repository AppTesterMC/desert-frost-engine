#!/usr/bin/env python3
"""Run staged floppy journal round trips through the engine save menus."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'scripts'))
from dune_save_patch import unpack, pack

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--binary', required=True, type=Path)
parser.add_argument('--data', required=True, type=Path)
parser.add_argument('--original-save', required=True, type=Path)
parser.add_argument('--load-script', required=True, type=Path, help='menu input ending at checkpoint ch16-00-loaded')
parser.add_argument('--out', required=True, type=Path, help='new output directory')
args = parser.parse_args()
out = args.out.resolve()
out.mkdir(exist_ok=False)
binary = args.binary.resolve(strict=True)
data = args.data.resolve(strict=True)
original = args.original_save.resolve(strict=True)
source = original.read_bytes()
source_body = unpack(source)
initial_hash = hashlib.sha256(binary.read_bytes()).hexdigest()
aux, state_size, state_cursor = 0x317f, 4718, 0x11ca
native_words = [33870,33871,72,33872,29505,33873,33874,2182,33875,33876,6456,33878,33877,33879,10807]
loader = args.load_script.read_text()
if 'checkpoint ch16-00-loaded' not in loader:
    raise SystemExit('load script is missing the expected checkpoint')
pre = 'wait 6000\n' + loader.split('checkpoint ch16-00-loaded')[0] + 'checkpoint loaded\n'
save = 'click left 160 179\nwait 1600\nclick left 160 163\nwait 2500\ncheckpoint actual-save\nquit\n'
cases = [(str(n), n, True) for n in (0, 15, 80, 81)] + [('invalid-below', 0xae, False), ('invalid-odd', 0xb0, False), ('invalid-over', 0x153, False)]
results = []
for name, value, valid in cases:
    body = bytearray(source_body)
    if valid:
        # Leave the original opaque tail intact, including nonzero bytes.
        for i in range(value):
            struct.pack_into('<H', body, aux + 2*i, native_words[i % len(native_words)])
        cursor = 0xaf + 2*value
    else:
        cursor = value
    struct.pack_into('<H', body, len(body) - state_size + state_cursor, cursor)
    seed = bytes(pack(body, source[:6]))
    folder = out / name
    saves = folder / 'saves'
    frames = folder / 'frames'
    saves.mkdir(parents=True)
    frames.mkdir()
    (saves / 'DUNE21S1.SAV').write_bytes(seed)
    (folder / 'seed.SAV').write_bytes(seed)
    (folder / 'input.script').write_text(pre + (save if valid else 'quit\n'))
    (folder / 'game.ini').write_text('[scummvm]\ndune_input=' + str(folder / 'input.script') + '\nsavepath=' + str(saves) + '\ndune_checkpoint_dir=' + str(frames) + '\ndune_rng_seed=1\ndune_no_music=1\n')
    for attempt in range(5):
        launch_log = folder / f'stdout-{attempt}.log'
        with launch_log.open('w') as log:
            proc = subprocess.run([binary, '-c', folder / 'game.ini', '--gfx-mode=surfacesdl', '--no-fullscreen', '--path=' + str(data), 'dune:dune'], cwd=folder, env=dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software'), stdout=log, stderr=subprocess.STDOUT, timeout=90)
        if proc.returncode == 0:
            break
        if 'SDL_BlitSurface failed: Parameter' not in launch_log.read_text() or (saves / 'dune-ios.log').exists():
            raise RuntimeError(f'{name}: process exited {proc.returncode}')
    if proc.returncode:
        raise RuntimeError(f'{name}: SDL startup repeatedly failed')
    log = (saves / 'dune-ios.log').read_text()
    if valid:
        assert 'Saves: slot 0 loaded' in log and 'Saves: DUNE21S1.SAV written' in log, name
        after = unpack((saves / 'DUNE21S1.SAV').read_bytes())
        assert after[aux:aux+162] == body[aux:aux+162], name + ': journal block changed'
        assert struct.unpack_from('<H', after, len(after) - state_size + state_cursor)[0] == cursor, name + ': cursor changed'
    else:
        assert 'invalid floppy journal cursor' in log and 'Saves: slot 0 loaded' not in log, name
        assert (saves / 'DUNE21S1.SAV').read_bytes() == seed, name + ': rejected save changed'
    results.append({'case': name, 'cursor': cursor, 'valid': valid, 'seed_sha256': hashlib.sha256(seed).hexdigest()})
    print('PASS', name, flush=True)
assert hashlib.sha256(binary.read_bytes()).hexdigest() == initial_hash
(out / 'result.json').write_text(json.dumps({'binary_sha256': initial_hash, 'original_sha256': hashlib.sha256(source).hexdigest(), 'results': results}, indent=2) + '\n')
