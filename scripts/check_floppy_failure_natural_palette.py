#!/usr/bin/env python3
"""Compare a bounded failure-screen palette after a natural-save wait replay.

This verifies already recorded original and engine runs. The capture uses an
original campaign save and normal input; it is not a full campaign, a complete
screen comparison, or a synchronization of runtime clocks and random state.
"""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

SEED = '35bc7e21e5d3f4c25c1220721076b33e6c1bf99e82d67d2d6e884c01b0e5b67d'
SCRIPT = '8aa0178ba68bf4cc9bd370646d09a5c1a73bc2e84a49af09ca75ce8be241a6a9'
NATIVE_EXE = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_FRAME = 'f623924f3f824c4646de9c19cb0880957346da432ce655192fb29fab79076304'
NATIVE_DS = 'b88684d430150746a97a4672ea446c8e09b048811160fe1e753a7ae6e234b28c'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit('FAIL ' + message)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--native-run', type=Path, required=True)
    ap.add_argument('--engine-run', type=Path, required=True)
    ap.add_argument('--engine', type=Path, required=True)
    a = ap.parse_args()
    native, run = a.native_run.resolve(strict=True), a.engine_run.resolve(strict=True)
    original = json.loads((native / 'prelaunch.json').read_text())
    original_result = json.loads((native / 'result.json').read_text())
    engine = json.loads((run / 'prelaunch.json').read_text())
    engine_result = json.loads((run / 'result.json').read_text())
    require(original['seed'] == sha(native / 'drive/DUNE21S1.SAV') == SEED, 'original starting save')
    require(original['exe'] == original_result['exe_after'] == sha(native / 'drive/DUNEPRG.EXE') == NATIVE_EXE,
            'original executable')
    require(original_result.get('exit_code') == 0 and original['host'] == original_result['host_after'],
            'original runner completion')
    require(original['script'] == sha(native / 'input.script') == SCRIPT, 'original inputs')
    require(engine['seed'] == sha(run / 'saves/DUNE21S1.SAV') == SEED
            and engine['script'] == engine['original_script'] == SCRIPT
            and sha(run / 'input.script') == SCRIPT, 'engine input and starting save provenance')
    require(engine['engine'] == engine_result['engine_after'] == sha(a.engine)
            and engine_result.get('exit_code') == 0, 'engine binary and runner completion')
    native_frame, native_ds = native / 'frames/wait-7.png', native / 'frames/wait-7.ds.bin'
    require(sha(native_frame) == NATIVE_FRAME and sha(native_ds) == NATIVE_DS, 'original ending checkpoint')
    data = native_ds.read_bytes()
    require(len(data) == 65536 and int.from_bytes(data[2:4], 'little') == 0x16c5,
            'original ending clock')
    log = (run / 'saves/dune-ios.log').read_text(encoding='latin-1')
    before = log.find('Command selected: WAIT FOR EVENING')
    ending = log.find('Story: the ending', before)
    checkpoint = log.find('checkpoint wait-6', ending)
    require(0 <= before < ending < checkpoint, 'engine did not reach ending after the wait')
    with Image.open(native_frame) as native_image, Image.open(run / 'frames/wait-6.png') as engine_image:
        # This region contains only sky, outside the portrait and caption. It
        # catches an old desert fade changing the ending's palette. Original
        # and engine render at different transition times; it is not a full
        # visual comparison.
        original_sky = native_image.convert('RGB').crop((0, 0, 20, 40))
        engine_sky = engine_image.convert('RGB').crop((0, 0, 20, 40))
        mean = ImageStat.Stat(ImageChops.difference(original_sky, engine_sky)).mean
    require(max(mean) <= 5, f'failure-screen sky palette mean channel differences {mean!r}')
    print(f'PASS bounded natural-save failure-screen sky palette: mean RGB differences {mean!r}')
    print('LIMIT: recorded run, bounded sky region, no full campaign or exact transition timing claim')


if __name__ == '__main__':
    main()
