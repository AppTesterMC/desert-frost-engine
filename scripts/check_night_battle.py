#!/usr/bin/env python3
"""Check which silhouette a DOS night battle shows.

The original keeps the sprite of ATTACK.HSQ in ds:11dd (floppy ds:11ea):
0x31 until it meets a battle, then, on arrival and in each period of the
battle, 0x2f for a sietch, 0x30 for the palace, a village and the Harkonnen
palace, and for a fortress 0x33 on the CD and 0x31 + (type & 3) on the floppy
(floppy 5dfb-5e37, CD 505f-5075). A loaded game shows what it was saved with.

The engine writes its own save of the Harkonnen palace under attack
(dune_story_setup=endless-play). The script patches copies of it (the kept
sprite, and the place's type for the fortress cases), loads each through the
game's menu and lets a period pass. These are constructed states; the
original's picture of the first one is captured (endgame/endless-play,
ep-0-room: 0x31).

The game files are the user's own; the saves stay in the output folder.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

import dune_save_patch

SEGMENT = {'floppy': (4718, 0x11ea), 'cd': (4705, 0x11dd)}
# The place under attack is record 1 at ds:0100 + 28; its type is byte 8.
TYPE = 0x100 + 28 + 8


def run(engine, data, out, config, script):
    (out / 'saves').mkdir(parents=True, exist_ok=True)
    (out / 'input.script').write_text(script)
    (out / 'frames').mkdir(exist_ok=True)
    (out / 'engine.ini').write_text('[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_rng_seed=1\n%s' % (
        out / 'saves', out / 'input.script', out / 'frames', config))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with open(out / 'stdout.log', 'w') as stream:
        try:
            subprocess.run([str(engine), '-c', str(out / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=%s' % data, 'dune'], cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                           timeout=200)
        except subprocess.TimeoutExpired:
            pass
    log = out / 'saves' / 'dune-ios.log'
    return log.read_text(errors='replace') if log.exists() else ''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine', help='the engine binary')
    parser.add_argument('output', help='new folder for the runs and their pictures; must not exist')
    parser.add_argument('--data', required=True, help='the floppy folder, or the folder with the CD files')
    args = parser.parse_args()
    engine = Path(args.engine).resolve()
    out = Path(args.output).resolve()
    data = Path(args.data).resolve()
    release = 'cd' if (data / 'DUNE.DAT').exists() else 'floppy'
    size, kept = SEGMENT[release]
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error('output already exists: %s' % out)

    run(engine, data, out / 'setup', 'dune_story_setup=endless-play\ndune_setup_save=1\n', 'wait 15000\nquit\n')
    saves = sorted((out / 'setup' / 'saves').glob('DUNE*.SAV'))
    if not saves:
        print('FAIL the setup wrote no save')
        return 1
    packed = saves[0].read_bytes()

    # The clicks of tests' endless-play scene: map, globe, LOAD GAME, Log 1, back to the room.
    # LOAD GAME is the globe menu's fourth row on the floppy, its third on the CD.
    load = ('wait 500\nclick left 160 163\nwait 3000\nclick left 35 176\nwait 3000\nclick left 160 %d\nwait 2000\n'
            'click left 160 163\nwait 10000\nclick left 160 163\nwait 3000\nclick left 160 163\nwait 4000\n'
            'checkpoint loaded\nperiods 1\nwait 3000\ncheckpoint later\nquit\n') % (179 if release == 'cd' else 187)
    # name: (place type, kept sprite in the save, sprite after a period)
    fortress = (0x33, 0x33) if release == 'cd' else (0x33, 0x34)
    cases = {
        'kept-intro': (0x30, 0x31, 0x30),
        'kept-fort': (0x30, 0x33, 0x30),
        'fort-2': (0x2a, 0x31, fortress[0]),
        'fort-3': (0x2b, 0x31, fortress[1]),
        'sietch': (0x05, 0x31, 0x2f),
    }
    failures = []
    for name, (place_type, loaded, later) in cases.items():
        body = bytearray(dune_save_patch.unpack(packed))
        base = len(body) - size
        body[base + TYPE] = place_type
        body[base + kept] = loaded
        folder = out / name
        (folder / 'saves').mkdir(parents=True)
        (folder / 'saves' / saves[0].name).write_bytes(dune_save_patch.pack(bytes(body), packed))
        log = run(engine, data, folder, '', load)
        seen = [int(x, 16) for x in re.findall(r'Battle: .*backdrop (0x[0-9a-f]+)', log)]
        print('%s %s (type %#x): backdrops %s' % (release, name, place_type, [hex(x) for x in seen]))
        want = [loaded] if loaded == later else [loaded, later]
        if seen != want:
            failures.append('%s: %s, expected %s' % (name, [hex(x) for x in seen], [hex(x) for x in want]))

    for failure in failures:
        print('FAIL', failure)
    print('FAIL' if failures else 'PASS')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
