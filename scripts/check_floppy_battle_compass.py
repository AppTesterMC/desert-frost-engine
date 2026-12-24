#!/usr/bin/env python3
"""Check that the DOS floppy compass does nothing in a battle, as the original's does.

In a battle (ds:2b set) the original blanks the compass box (floppy CS:329f
jumps to 32be, which loads the element list at ds:23b0; its five elements all
have the handler RET at 133d, so their clicks do nothing). The CD does the
same (CD seg000:2ffb jumps to 301a, the list at ds:1d1e, handler RET at
seg000:0f66). The arrow keys and a tap on the view are no different, so none
of them moves Paul until the battle is over.

Each case loads a hash-checked floppy save supplied by the user, patched with
a battle flag (ds:2b = 1, BATTLE_PATCH) that no original play produces: the
saved fortress with nothing left to fight, in which the next period ends the
battle. The original cannot be replayed in it, so the expectations rest on
the code above and on the engine's own log; the pictures are checked for a
blank box (one colour) or for the lit arrows. The cases walk with ordinary
clicks and keys in the fast-capture harness. This does not establish
real-time pacing, the Amiga or Sega CD releases, or whole-campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from PIL import Image

import dune_save_patch

# The held Arrakeen-Timin fortress save (made by the original, see
# check_floppy_room_people.py): Paul stands at the front, room 1.
FORT = 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447'
# A battle flag (ds:2b) with no attacker: the next period ends the battle.
BATTLE_PATCH = ((0x2b, (0x01,)),)
BATTLE_SHA256 = '44dba49a098a6e0d990252b241e4836aac570e4c17d32ffbd4c17fc872516e28'
# The compass box: the panel's fill (colour 240) of columns 254-295 and rows
# 162-192 (floppy CS:d135-d14d, ds:2974 = 254, 162, 296, 193, the far edges
# outside). Column 296 and row 193 are the panel's art.
COMPASS_BOX = (254, 162, 296, 193)

ROOM_LINE = re.compile(r'Room (\d+) of place (\d+) \(type')

CASES = {
    # In the battle, Paul at the front: the four arrows, the arrow keys, and
    # a tap in the middle and at each side of the view move nothing. The
    # log counts one "does nothing" line per arrow click or key (8).
    'front': {
        'script': 'floppy-battle-compass.script',
        'sha256': FORT,
        'patch': BATTLE_PATCH,
        'patched_sha256': BATTLE_SHA256,
        'expected': ('Battle: the night battle at place 3', 'checkpoint bc-01-front', 'checkpoint bc-02-keys',
                     'checkpoint bc-03-taps'),
        'count': {'Battle: the compass does nothing': 8},
        'only_room': ('1', '3'),
        'pictures': (
            ('bc-01-front', 'uniform'),
            ('bc-02-keys', 'uniform'),
            ('bc-03-taps', 'uniform'),
        ),
        'summary': 'in a battle the four arrows, the arrow keys and the taps on the view do not move Paul, and the box is blank',
    },
    # A talk during the battle: the arrows take no click, the talk goes on
    # (no "the talk ends"), and the box stays blank with the talk up.
    'talk': {
        'script': 'floppy-battle-compass-talk.script',
        'sha256': FORT,
        'patch': BATTLE_PATCH,
        'patched_sha256': BATTLE_SHA256,
        'expected': ('checkpoint bt-01-talk', 'checkpoint bt-02-talk-arrows', 'checkpoint bt-03-talk-page'),
        'count': {'Battle: the compass does nothing (the talk goes on)': 2},
        'unexpected': ('Tap: compass during a talk',),
        'only_room': ('1', '3'),
        'pictures': (
            ('bt-01-talk', 'uniform'),
            ('bt-02-talk-arrows', 'uniform'),
        ),
        'summary': 'in a battle a talk is not ended by an arrow, and its box stays blank',
    },
    # After the battle the box shows its arrows again, and the up arrow walks
    # Paul into room 2.
    'over': {
        'script': 'floppy-battle-compass-over.script',
        'sha256': FORT,
        'patch': BATTLE_PATCH,
        'patched_sha256': BATTLE_SHA256,
        'expected': ('checkpoint bo-01-over', 'Tap: room 1 at (274, 167) -> up', 'Room 2 of place 3 (type 0x2b'),
        'pictures': (
            ('bo-01-over', 'arrows'),
        ),
        'summary': 'when the battle is over the compass is drawn again and walks Paul',
    },
}


def box_state(path):
    """'uniform' when the compass box is one colour (blank), else 'arrows'."""
    with Image.open(path) as image:
        picture = image.convert('RGB')
    if picture.size != (320, 200):
        return 'not 320x200'
    colours = picture.crop(COMPASS_BOX).getcolors(maxcolors=1 << 16)
    return 'uniform' if len(colours) == 1 else 'arrows'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, required=True, help='folder holding the original DUNE21S1.SAV')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed = args.saves.resolve(strict=True) / 'DUNE21S1.SAV'
    if not seed.is_file():
        parser.error('saves needs DUNE21S1.SAV')
    if hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
        parser.error('slot 1 does not match the retained original save for this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    copied = out / 'saves' / seed.name
    shutil.copyfile(seed, copied)
    packed = copied.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - 4718
    for offset, values in case['patch']:
        body[base + offset:base + offset + len(values)] = bytes(values)
    copied.write_bytes(dune_save_patch.pack(body, packed))
    if hashlib.sha256(copied.read_bytes()).hexdigest() != case['patched_sha256']:
        parser.error('the staged save differs from the one checked')
    script = root / 'tests/regression' / case['script']
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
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
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position = 0
    missing = []
    for part in case.get('expected', ()):
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    unexpected = [part for part in case.get('unexpected', ()) if part in log]
    miscounted = [f'{part!r} {log.count(part)} times, not {times}'
                  for part, times in case.get('count', {}).items() if log.count(part) != times]
    # Paul's rooms once the battle has loaded (the new game's first room is place 0).
    battle_log = log[log.find('Battle: the night battle'):] if 'Battle: the night battle' in log else ''
    rooms = {match for match in ROOM_LINE.findall(battle_log)}
    only = case.get('only_room')
    walked = sorted(f'room {room} of place {place}' for room, place in rooms if only and (room, place) != only)
    differing = []
    for checkpoint, expected in case['pictures']:
        picture = out / 'frames' / (checkpoint + '.png')
        if not picture.is_file():
            differing.append(f'{checkpoint} missing')
            continue
        state = box_state(picture)
        if state != expected:
            differing.append(f'{checkpoint} is {state}, not {expected}')
    if result.returncode or missing or unexpected or miscounted or walked or differing:
        print(f'FAIL {args.case}: engine exit {result.returncode}; missing or out of order {missing}; '
              f'unexpected {unexpected}; miscounted {miscounted}; Paul went to {walked}; '
              f'pictures {differing}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
