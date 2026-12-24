#!/usr/bin/env python3
"""Check that the DOS CD's clock runs through a room talk.

The case starts from the original CD program's own new-game save
(DUNE37S0.SAV, checked by SHA-256), unpatched: the Duke in the throne room
is tapped and his talk stays up for 130 s, then it is closed and the game is
saved. The CD's timer (seg000:ef84, gate ds:2788) is paused only by the five
places that call seg000:b2b9 (CD 0ea6, 177e, 2c5d, aeec, b2aa: the mirror,
the scene, the dream, the book, the menu), which the floppy's pausers
(b19e) share. A room talk calls none of them, so the clock keeps running:
two periods (a period is about 60 s) must pass in 130 s. The time word
(ds:2) was 2 at the load and must be at least 4 in the save. The expectation
comes from the CD code, which was read; the original program was not run.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import dune_save_patch

SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
BODY_BYTES, DATA_BYTES = 22138, 4705
TIME_AT_LOAD, MIN_PERIODS = 2, 2


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--original-save', type=Path, required=True, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    packed = args.original_save.read_bytes()
    if hashlib.sha256(packed).hexdigest() != SAVE_SHA256:
        parser.error('unexpected original save')
    if len(dune_save_patch.unpack(packed)) != BODY_BYTES:
        parser.error('unexpected save layout')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    (out / 'saves' / 'DUNE37S1.SAV').write_bytes(packed)
    script = root / 'tests/regression/cd-talk-clock.script'
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_real_time=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=400)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    wrong = []
    if result.returncode:
        wrong.append(f'engine exit {result.returncode}')
    saved = out / 'saves' / 'DUNE37S2.SAV'
    if not saved.is_file():
        wrong.append('no save written')
    else:
        body = dune_save_patch.unpack(saved.read_bytes())
        time = body[len(body) - DATA_BYTES + 2] | body[len(body) - DATA_BYTES + 3] << 8
        if time < TIME_AT_LOAD + MIN_PERIODS:
            wrong.append(f'time word {time} after the talk; expected at least {TIME_AT_LOAD + MIN_PERIODS}')
    if wrong:
        print('FAIL cd talk clock: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd talk clock: the clock ran through the 130 s talk; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
