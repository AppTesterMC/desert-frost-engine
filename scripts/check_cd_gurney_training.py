#!/usr/bin/env python3
"""Check Gurney's army training bonus on the DOS CD.

Both cases start from the original CD program's own new-game save
(DUNE37S0.SAV, checked by SHA-256). The save is patched into a state the
original did not make: Gurney stands at place 12 (ds:101a = 0x80, 0x0d, as
in the save) with troop 1 at the same place, set to military training, and
the clock (ds:2) is at the last slot of its day, so the next slot the clock
runs is a new day (dune_real_time: the clock runs in real time).

CD seg000:6c71-6c83 and 7203-7210 (floppy 79dd-79f4 and 7f67) read the
word at ds:101a: when its low byte is 0x80, the trainer's place is the high
byte minus one; a troop there trains toward 160 and gets bit 0x08 of byte
0x11 (the troop 0x10 bits). The case "present" must show that bit; the case
"absent" (ds:101a = 0) must not. The expectations come from the CD code,
which was read; the original program was not run for this check.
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
TROOP_TABLE, TROOP_SIZE, TROOP = 0x8aa, 27, 1
BITS = 0x10  # troop byte 0x11 is BITS + 1
TRAINED_BIT = 0x08


def patch(data, case):
    """Return the ds bytes of a case: Gurney's place word and the trainer."""
    out = bytearray(data)
    out[0x101a:0x101c] = bytes([0x80, 0x0d]) if case == 'present' else bytes([0x00, 0x00])
    # The clock is at the last slot of day 1, as saved: the first slot the
    # clock runs (in real time, dune_real_time) is the first slot of day 2.
    out[2:4] = bytes([0x0f, 0x00])
    out[0x1174:0x1176] = bytes([0x0f, 0x00])
    occ = TROOP_TABLE + (TROOP - 1) * TROOP_SIZE + 3
    out[occ] = 0x04  # military training at the place the troop stands in
    return out


def run_case(case, engine, data, original, out):
    body = bytearray(original)
    base = len(body) - DATA_BYTES
    ds = patch(body[base:], case)
    body[base:] = ds
    saves = out / 'saves'
    saves.mkdir(parents=True)
    (saves / 'DUNE37S1.SAV').write_bytes(dune_save_patch.pack(body, original_packed))
    script = Path(__file__).resolve().parents[1] / 'tests/regression/cd-gurney-training.script'
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\ndune_real_time=1\nsavepath=' + str(saves) + '\n'
                      'dune_checkpoint_dir=' + str(out) + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = saves / 'dune-ios.log'
    for _ in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    wrong = []
    if result.returncode:
        wrong.append(f'engine exit {result.returncode}')
    saved = saves / 'DUNE37S2.SAV'
    if not saved.is_file():
        return wrong + ['no save written']
    state = dune_save_patch.unpack(saved.read_bytes())
    if len(state) != BODY_BYTES:
        return wrong + ['save not in the original layout']
    troop = state[base + TROOP_TABLE + (TROOP - 1) * TROOP_SIZE:][:TROOP_SIZE]
    trained = bool(troop[BITS + 1] & TRAINED_BIT)
    if case == 'present' and not trained:
        wrong.append('trainer at Gurney\'s place: bit 0x08 of troop byte 0x11 missing')
    if case == 'absent' and trained:
        wrong.append('no trainer at Gurney\'s place, yet bit 0x08 set')
    return wrong


original_packed = b''


def main():
    global original_packed
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--original-save', type=Path, required=True, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    original_packed = args.original_save.read_bytes()
    if hashlib.sha256(original_packed).hexdigest() != SAVE_SHA256:
        parser.error('unexpected original save')
    original = dune_save_patch.unpack(original_packed)
    if len(original) != BODY_BYTES:
        parser.error('unexpected save layout')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    wrong = []
    for case in ('present', 'absent'):
        folder = out / case
        folder.mkdir()
        for problem in run_case(case, engine, data, original, folder):
            wrong.append(f'{case}: {problem}')
    if wrong:
        print('FAIL cd gurney training: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd gurney training: trainer at Gurney\'s place gets bit 0x08, the absent case does not; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
