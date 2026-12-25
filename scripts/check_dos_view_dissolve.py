#!/usr/bin/env python3
"""Check the dissolve between a view with a sky and one without, on either DOS
release.

The original (floppy CS:30bb-30f7, CD seg000:2e05-2e44) compares, at every
present of a room, whether this view drew a sky with whether the last one
did; where they differ the new picture comes through driver effect 0x10
(floppy segvga 2c63, 2c4a, 2c82; the CD driver has the same code): one pixel
of every 4x4 cell a retrace, 16 steps to black and 16 steps to the new view,
the new palette between the two, the 152 view rows only. The views with a sky
are the desert, every place's room 1, the palace balcony and room 0x1005
(floppy 3c5c-3c90, CD 39ec-3a20).

The byte compared with is not part of a save, so the first view presented
after LOAD GAME is compared with the one seen before it: here a load from the
globe goes back to the globe, and leaving the map dissolves the village the
save stands in over the new game's throne room.

The save is an original DOS save (DUNE21Sn.SAV floppy, DUNE37Sn.SAV CD); a
copy of it is patched so Paul stands where each walk starts, loaded as Log 1
in a real-time run with the engine's movie recording on, which keeps one
picture a sweep. Every picture of a dissolve is compared with one computed
here from the pictures before and after it by a transliteration of the
driver's loop; the walks that must not dissolve must record none.

    palace   up and down between the throne room and Paul's room (no sky on
             either side: none); right to the balcony and back (one each way);
             down to the front door and back in (one each way)
    sietch   out of a room to the entrance and back in (one each way)
    village  the loaded view (one, over the flat map), turning in its only
             room (none)

--cases takes any of them.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

from dune_save_patch import pack, unpack

# The driver's table of sixteen positions in a 4x4 cell (CD DNVGA 2dc3's
# words, offsets y * 320 + x).
ORDER = [(1, 1), (0, 3), (3, 2), (2, 0), (0, 1), (2, 3), (0, 0), (1, 2),
         (3, 0), (1, 3), (2, 1), (3, 3), (2, 2), (1, 0), (3, 1), (0, 2)]
DURATIONS = [(n + 1) * 1000 // 70 - n * 1000 // 70 for n in range(32)]

UP, RIGHT, DOWN, LEFT = (275, 164), (291, 176), (275, 189), (258, 177)
STOP = (160, 179)
# The palace's walk from the throne room out and back in. The releases differ in
# who speaks up on the way: the CD's Leto holds Paul in the throne room, the
# floppy's Gurney has a line in the last hall.
def palace(cd):
    walks = [(UP, 'paul', False), (DOWN, 'throne', False), (RIGHT, 'balcony', True), (LEFT, 'back', True)]
    if cd:
        walks += [(DOWN, 'held', False), (STOP, 'stayed', False)]
    walks += [(DOWN, 'room4', False), (DOWN, 'room7', False)]
    walks += [(DOWN, 'room2', False)] if cd else [(DOWN, 'line', False), (STOP, 'room2', False)]
    return walks + [(DOWN, 'front', True), (UP, 'inside', True)]


# name: (place, room to stand in, whether the loaded view dissolves in, walks);
# a walk is (tap, picture's name, whether it dissolves). STOP is STOP TALKING:
# a compass arrow during a talk would close it and walk on (the original's rule).
CASES = {
    'palace': (0, 10, False, palace),
    'sietch': (45, 2, False, [(DOWN, 'outside', True), (UP, 'inside', True)]),
    'village': (20, 1, True, [(RIGHT, 'right', False), (LEFT, 'left', False)]),
}


def patched_save(source, place, room, cd):
    packed = source.read_bytes()
    body = unpack(packed)
    base = len(body) - (4705 if cd else 4718)
    record = 0x100 + place * 28
    kind = body[base + record + 8]
    body[base + 4] = body[base + 0x0b] = room
    body[base + 5] = body[base + 8] = kind
    body[base + 7] = place + 1
    body[base + 0x114e:base + 0x1150] = record.to_bytes(2, 'little')
    return pack(body, packed)


def script_for(walks, cd):
    load = ['wait 500', 'click left 160 163', 'wait 2000', 'click left 35 176', 'wait 2000',
            'click left 160 %d' % (179 if cd else 187), 'wait 1500', 'click left 160 163', 'wait 3000',
            'click left 160 163', 'wait 2000', 'checkpoint maps', 'click left 160 163', 'wait 3000',
            'checkpoint start']
    for (x, y), name, _ in walks:
        load += [f'click left {x} {y}', 'wait 2500']
        load.append(f'checkpoint {name}')
    return '\n'.join(load + ['quit', ''])


# The last scene (cs:128f): its action 9 brings the second shot of room 2 in
# with the same effect, though neither shot has a sky (floppy 1835-183a, CD
# 148d-1495). A queued dream with no line lets the engine start it.
FINALE = ['wait 100', 'wait 2600'] + ['click left 160 163', 'wait 2500'] * 9 + ['quit', '']


def run(engine, data, out, script, packed, cd, setup=None):
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    (out / 'movie').mkdir()
    if packed:
        (out / 'saves' / ('DUNE37S1.SAV' if cd else 'DUNE21S1.SAV')).write_bytes(packed)
    (out / 'input.script').write_text(script)
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\ndune_rng_seed=1\n'
                      'dune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_real_time=1\n'
                      f'savepath={out}/saves\ndune_checkpoint_dir={out}/frames\n'
                      f'dune_record={out}/movie\ndune_input={out}/input.script\n'
                      + (f'dune_story_setup={setup}\ndune_skip_cd_story=1\n' if setup else ''))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log = out / 'saves/dune-ios.log'
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', f'--path={data}', 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=400)
        if result.returncode == 0 or log.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    return result.returncode


def sweeps(movie):
    """The runs of 32 pictures that last one retrace each, in order."""
    frames = sorted(movie.glob('*.bmp'))
    lengths = [int(p.stem.split('-d')[1]) for p in frames]
    found, i = [], 0
    while i + 32 <= len(frames):
        if lengths[i:i + 32] == DURATIONS:
            found.append(frames[i:i + 32])
            i += 32
        else:
            i += 1
    return found


def pixels(path):
    with Image.open(path) as picture:
        return picture.convert('RGB').tobytes()


def expected(old, new, step):
    """The driver's screen after sweep `step` (0-31): sixteen sweeps that put
    colour 0 on one position of every cell (DNVGA 2dd4: 38 rows of 80 cells),
    then sixteen that copy the new picture's pixel to it."""
    screen = bytearray(old)
    if step >= 16:
        # The panel keeps its picture until the end; the new palette shows it.
        screen[320 * 152 * 3:] = new[320 * 152 * 3:]
    for sweep in range(step + 1):
        ox, oy = ORDER[sweep % 16]
        for cell_y in range(38):
            for cell_x in range(80):
                at = ((cell_y * 4 + oy) * 320 + cell_x * 4 + ox) * 3
                screen[at:at + 3] = b'\0\0\0' if sweep < 16 else new[at:at + 3]
    return bytes(screen)


def alike(a, b):
    """The share of the view's pixels two pictures have in common."""
    return sum(a[i:i + 3] == b[i:i + 3] for i in range(0, 320 * 152 * 3, 3)) / (320 * 152)


def check_dissolve(frames, before, after):
    shown = [pixels(p) for p in frames]
    old, new = shown[0], shown[31]
    for step in range(32):
        want = expected(old, new, step)
        if shown[step] != want:
            wrong = sum(shown[step][i:i + 3] != want[i:i + 3] for i in range(0, 320 * 200 * 3, 3))
            return f'sweep {step}: {wrong} pixels are not the driver\'s'
    # The pictures the sweeps run between: the view before the walk (its first
    # sweep has covered one pixel in sixteen) and the view after it.
    if before and alike(old, pixels(before)) < 0.90:
        return f'it does not start from the view before the walk ({alike(old, pixels(before)):.0%} alike)'
    if after and alike(new, pixels(after)) < 0.95:
        return f'it does not end on the view after the walk ({alike(new, pixels(after)):.0%} alike)'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='the CD folder or a floppy data folder')
    parser.add_argument('--original-save', type=Path, required=True, help='an early original DOS save of that release')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--cases', nargs='*', default=list(CASES), choices=list(CASES))
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    cd = (data / 'DNCDPRG.EXE').is_file()
    save = args.original_save.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    failures, counted = [], 0
    for case in args.cases:
        place, room, loads, walks = CASES[case]
        if callable(walks):
            walks = walks(cd)
        folder = out / case
        code = run(engine, data, folder, script_for(walks, cd), patched_save(save, place, room, cd), cd)
        problems = [f'engine exit {code}'] if code else []
        names = ['maps', 'start'] + [name for _, name, _ in walks]
        missing = [n for n in names if not (folder / 'frames' / f'{n}.png').is_file()]
        if missing:
            problems.append('no picture ' + ', '.join(missing))
        else:
            want, previous = [('maps', 'start')] if loads else [], 'start'
            for _, name, dissolves in walks:
                if dissolves:
                    want.append((previous, name))
                previous = name
            found = sweeps(folder / 'movie')
            if len(found) != len(want):
                problems.append(f'{len(found)} dissolves recorded, {len(want)} expected '
                                f'({", ".join(f"{a} to {b}" for a, b in want) or "none"})')
            else:
                for frames, (before, after) in zip(found, want):
                    wrong = check_dissolve(frames, folder / 'frames' / f'{before}.png',
                                           folder / 'frames' / f'{after}.png')
                    if wrong:
                        problems.append(f'{before} to {after}: {wrong}')
                    counted += 1
        if problems:
            failures.append(f'{case}: ' + '; '.join(problems))
    release = 'CD' if cd else 'floppy'
    folder = out / 'finale'
    code = run(engine, data, folder, '\n'.join(FINALE), None, cd, 'vision-idle-no-line-pending-scene')
    found = sweeps(folder / 'movie')
    wrong = f'engine exit {code}' if code else f'{len(found)} dissolves recorded, 1 expected' if len(found) != 1 else \
        check_dissolve(found[0], None, None)
    if wrong:
        failures.append(f'finale: {wrong}')
    else:
        counted += 1
    if failures:
        print(f'FAIL view dissolve ({release}): ' + ' | '.join(failures) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS view dissolve ({release}, {", ".join(args.cases)}, the last scene): {counted} dissolves, every one of their 32 '
          f'sweeps as the driver draws it, and none between two views alike; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
