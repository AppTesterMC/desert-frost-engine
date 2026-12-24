#!/usr/bin/env python3
"""Check two things the DOS CD engine shows behind a talking companion.

The engine walks from a new game on the user's CD files to Carthag-Tuek, where
Gurney joins Paul. No capture of the CD shows either case, so neither compares
with the original's pixels, and neither says anything about the other releases.

follower-talk: Gurney is spoken to again as a follower with the Fremen chief in
the room. The original zooms an empty room only around a speaker who has a
marker (seg000:3af9, the same code as the floppy's CS:3d68), so the chief stays
beside the portrait. A rectangle of the talk is compared with the same
rectangle of the engine's own room picture.

front-zoom: Gurney stays at the front of the sietch and is spoken to there. The
original leaves the parked ornithopters out of a zoomed room (3b28 sets
ds:47a4 bit 7, 3a4a skips them; floppy 3d97, 3cb9). The rectangle at the right
edge of the view, where the craft's nose would show, is compared with the sand
the engine draws there without it.

Needs Pillow.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops

# The Fremen chief's head and body where they show beside Gurney's portrait
# and above the subtitle.
CHIEF = (120, 70, 160, 100)
# The right edge of the zoomed view above the subtitle, and the SHA-256 of its
# VGA 6-bit colours with no ornithopter in it.
EDGE = (288, 36, 320, 108)
SAND = 'a893f8ec6a22f212598ed53c1646ed45d9c32ebeaac56dc3f3dd8b6e9b710029'
CASES = {
    'follower-talk': ('cd-room-commands-follower-talk.script',
                      # The rows before the second talk show the chief still in
                      # the room: without him the two pictures would be alike.
                      ('command Gurney HALLECK', 'Talk command: " COME WITH ME "', 'Talk command: STOP TALKING',
                       'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen] [Gurney HALLECK]', 'Script line 45: checkpoint room',
                       'command Gurney HALLECK'),
                      'the room stays as it is behind a follower'),
    'front-zoom': ('cd-room-commands-front-zoom.script',
                   ('Talk command: " STAY HERE "', 'command Gurney HALLECK', 'Talk: zoom on person 4'),
                   'the zoomed room is without the parked ornithopter'),
}


def crop(path, box):
    with Image.open(path) as image:
        return image.convert('RGB').crop(box)


def difference(case, frames):
    """What differs from what the case expects, or None."""
    if case == 'follower-talk':
        pictures = [frames / 'room.png', frames / 'follower.png']
        if not all(picture.is_file() for picture in pictures):
            return 'no pictures'
        box = ImageChops.difference(*(crop(picture, CHIEF) for picture in pictures)).getbbox()
        return box and f'the room changed behind the follower in {box}'
    picture = frames / 'zoomed.png'
    if not picture.is_file():
        return 'no picture'
    found = hashlib.sha256(bytes(value >> 2 for value in crop(picture, EDGE).tobytes())).hexdigest()
    return None if found == SAND else f'the right edge of the zoomed view is {found}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='folder of the DOS CD files')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    name, expected, summary = CASES[args.case]
    script = root / 'tests/regression' / name
    config = out / 'game.ini'
    # Rotation 8 at Carthag-Tuek puts the chief where the portrait leaves him
    # to be seen, and Gurney at the front where the craft is inside his window.
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_room_rotations=8,6,2,7\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=400)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position = 0
    missing = []
    for part in expected:
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    differing = difference(args.case, out / 'frames')
    if result.returncode or missing or differing:
        print(f'FAIL {args.case}: engine exit {result.returncode}; missing or out of order {missing}; '
              f'{differing}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {summary}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
