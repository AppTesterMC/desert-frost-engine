#!/usr/bin/env python3
"""Check that the DOS CD engine leaves the room as it is behind a follower who talks.

The engine walks from a new game on the user's CD files to Carthag-Tuek, where
Gurney joins Paul, and talks to him again with the Fremen chief in the room.
The original zooms an empty room only around a speaker who has a marker
(seg000:3af9, the same code as the floppy's CS:3d68), so the chief stays
beside the portrait. No capture of the CD shows a follower talking: this
compares a rectangle of the talk with the same rectangle of the engine's own
room picture. It says nothing about the other releases.

Needs Pillow.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops

# The Fremen chief's head and body where they show beside Gurney's portrait
# and above the subtitle.
CHIEF = (120, 70, 160, 100)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
    script = root / 'tests/regression/cd-room-commands-follower-talk.script'
    config = out / 'game.ini'
    # Rotation 8 at Carthag-Tuek puts the chief where the portrait leaves him
    # to be seen.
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
    for part in ('command Gurney HALLECK', 'Talk command: " COME WITH ME "', 'command Gurney HALLECK'):
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    frames = [out / 'frames' / (name + '.png') for name in ('room', 'follower')]
    differing = 'no pictures'
    if all(frame.is_file() for frame in frames):
        room, talk = (Image.open(frame).convert('RGB').crop(CHIEF) for frame in frames)
        differing = ImageChops.difference(room, talk).getbbox()
    if result.returncode or missing or differing:
        print(f'FAIL cd-follower-talk: engine exit {result.returncode}; missing or out of order {missing}; '
              f'room changed behind the follower in {differing}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd-follower-talk: the room stays as it is behind a follower on the CD; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
