#!/usr/bin/env python3
"""Check talk rules the DOS CD shares with the floppy.

Both cases start from the original CD program's own save of a new game
(DUNE37S0.SAV, checked by SHA-256), supplied by the user.

- startup: the engine starts a new game and saves it. The dialogue table of its
  save must mark the same lines of the phase triggers as said as the
  original's: the two the start-up scans say (entries at 4442 and 4446), not
  the next (4450).
- verbs: a copy of the save is patched into a constructed state: Paul has met
  Stilgar and stands with Jessica in the second cave of the sietch of troop 1,
  where Gurney and that troop wait. The engine loads it. The Fremen's verb must
  read " RALLY ME " (CD seg000:90ed); Gurney's topic must go on after COME WITH
  ME (95e2); and once he follows, the room behind his portrait must keep the
  people (3af9, 3b21). These expectations come from the CD code, which was
  read; none of them was replayed in the original program.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

import dune_save_patch

SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
BODY_BYTES, DIALOGUE, DATA_BYTES = 22138, 12833, 4705
# (offset in ds, bytes): room 2 of place 12 (ds:4-8, ds:0b, ds:114e), the
# met-Stilgar flag (ds:0a) and Jessica's record beside Paul.
PATCH = ((0x04, (2, 0x00, 0x80, 13, 0x00)), (0x0a, (0x10,)), (0x0b, (2,)), (0x114e, (0x50, 0x02)),
         (0xfe8, (2, 0x00, 0x80, 13)))
STARTUP_LINES = {4442: True, 4446: True, 4450: False}
VERB_LINES = (
    'Talk command: " RALLY ME "',
    'Troops: troop 1 rallied',
    'Talk command: " COME WITH ME "',
    'Dialogue: entry 1886,',
    'Talk command: " TALK TO ME "',
    'Dialogue: entry 1660,',
    'Talk command: STOP TALKING',
)
# The view behind the follower's portrait, right of it, with Jessica and the
# Fremen chief standing in it.
FOLLOWER_BOX = (130, 0, 320, 120)
FOLLOWER_SHA256 = '1ac32a2905c0875bc313eb49b2e1178670bf61d95ba62712613e083b9749c9e2'


def six_bit_hash(path, box):
    """SHA-256 of a rectangle of a 320x200 picture in VGA 6-bit colours."""
    with Image.open(path) as image:
        picture = image.convert('RGB')
    if picture.size != (320, 200):
        return 'not 320x200'
    return hashlib.sha256(bytes(value >> 2 for value in picture.crop(box).tobytes())).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('case', choices=('startup', 'verbs'))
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
    original = dune_save_patch.unpack(packed)
    if len(original) != BODY_BYTES:
        parser.error('unexpected save layout')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    if args.case == 'verbs':
        body = bytearray(original)
        base = len(body) - DATA_BYTES
        for offset, values in PATCH:
            body[base + offset:base + offset + len(values)] = bytes(values)
        (out / 'saves' / 'DUNE37S1.SAV').write_bytes(dune_save_patch.pack(body, packed))
    script = root / 'tests/regression' / ('cd-new-game-save.script' if args.case == 'startup'
                                          else 'cd-talk-verbs.script')
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    for attempt in range(5):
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
    if args.case == 'startup':
        saved = out / 'saves' / 'DUNE37S2.SAV'
        body = dune_save_patch.unpack(saved.read_bytes()) if saved.is_file() else b''
        if len(body) != BODY_BYTES:
            wrong.append('no save in the original layout')
        else:
            for offset, said in STARTUP_LINES.items():
                theirs, ours = original[DIALOGUE + offset] & 0x80, body[DIALOGUE + offset] & 0x80
                if bool(theirs) != said:
                    wrong.append(f'the original save differs from the expectation at {offset}')
                if ours != theirs:
                    wrong.append(f'entry {offset}: said bit {ours:#x}, the original {theirs:#x}')
        summary = 'the start-up lines stay said, as in the original CD save'
    else:
        log = log_path.read_text(errors='replace') if log_path.is_file() else ''
        position = 0
        for part in VERB_LINES:
            found = log.find(part, position)
            if found < 0:
                wrong.append(f'missing or out of order: {part}')
                break
            position = found + len(part)
        picture = out / 'frames' / 'follower-talk.png'
        found = six_bit_hash(picture, FOLLOWER_BOX) if picture.is_file() else 'no picture'
        if found != FOLLOWER_SHA256:
            wrong.append(f'the room behind the follower differs ({found})')
        summary = '" RALLY ME ", the topic goes on, and the follower talks in front of the others'
    if wrong:
        print(f'FAIL {args.case}: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {summary}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
