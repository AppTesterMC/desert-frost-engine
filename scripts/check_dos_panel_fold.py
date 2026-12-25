#!/usr/bin/env python3
"""Check the command panel's fold on either DOS release.

An action that pushes or pops a menu of the command panel asks for the fold
(ds:fed6, CD dce6), and the next draw of the panel runs it (floppy
CS:cce4-cd02, CD seg000:d280-d2bc): the two hands close, seventeen steps of
driver effect 0x14 (floppy, one call) or 0x18 (CD, one step a call, each six
ticks long) fold the old menu into the new one, and the hands open.

The engine runs in real time with its movie recording on:

    talk     Duke Leto's row on a new game, then STOP TALKING: a fold each
    lists    on the globe, LOAD GAME and its Cancel (a fold each), SAVE GAME,
             whose push asks for none (CS:b171), and its Cancel (one)
    cockpit  the ornithopter's cockpit (dune_test_cockpit) and its Cancel:
             a fold each

Every step's picture of the fold's 136 x 41 pixels must be the one computed
here by a transliteration of the CD driver's step routine (DNVGA 3282 and
31c1; the floppy's draws the same), and the steps must last as the release's
do: two retraces each on the floppy, six ticks each on the CD.

--data takes the CD folder or a floppy folder.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image

# The driver's table at cs:30f0 (file 2ff0): for step cl, al rows are copied,
# then ah rows are left out.
TABLE = {1: (17, 1), 2: (7, 1), 3: (4, 1), 4: (2, 1), 5: (3, 2), 6: (4, 5), 7: (1, 2), 8: (1, 5),
         10: (1, 5), 11: (1, 2), 12: (4, 5), 13: (3, 2), 14: (2, 1), 15: (4, 1), 16: (7, 1), 17: (17, 1)}
BOX = (92, 159, 228, 200)


def draw_step(screen, source, step, solid, dark, light):
    """One frame of the fold into the linear 320-wide screen (cs:31c1; cl = 9
    at 3180). source is the old menu for the steps over 9, the new below."""
    def words(at, first, second):  # rep stosw, 0x44 words
        for i in range(0x88):
            screen[at + i] = second if i & 1 else first

    def move(to, from_, image):  # rep movsw, 0x44 words
        screen[to:to + 0x88] = image[from_:from_ + 0x88]

    if step == 9:
        at = 0xc71c
        for _ in range(16):
            words(at, solid, solid)
            at += 0x140
        pair = (dark, light)  # ax = f208: the low byte, 08, goes first
        for _ in range(8):
            words(at, *pair)
            pair = (pair[1], pair[0])
            at += 0x140
        for _ in range(16):
            words(at, solid, solid)
            at += 0x140
        return

    di = 0xe01c
    bp = di - 0x140
    move(di, di, source)
    di += 0x140
    si, bx, dx = di, bp, 0x14
    al, ah = TABLE[step]
    saved = (al, ah)
    first = True
    while True:
        if not first:
            si -= 0x1c8
            di -= 0x1c8
            bx += 0xb8
            bp += 0xb8
        first = False
        dx -= 1
        if dx < 0:
            break
        move(di, si, source)
        di += 0x88
        si += 0x88
        move(bp, bx, source)
        bp += 0x88
        bx += 0x88
        al -= 1
        if al:
            continue
        dx -= ah
        if dx <= 0:
            di -= 0x1c8
            bp += 0xb8
            break
        while ah:
            si -= 0x140
            bx += 0x140
            ah -= 1
        al, ah = saved

    # The dithered edges (3230-3262): `step` pairs of rows below 9, 18 - step
    # above it, bx at bp and ax at di, each pair swapping its two bytes; then
    # solid rows until di passes the box's top (3264-327f).
    bx, ax = (solid, solid), (dark, light)  # fefe and f208, low byte first
    count = step
    if step >= 9:
        count = 18 - step
        bx, ax = ax, bx
    for _ in range(count):
        words(bp, *bx)
        words(di, *ax)
        ax, bx = ax[::-1], bx[::-1]
        di -= 0x140
        bp += 0x140
    while True:
        words(bp, solid, solid)
        words(di, solid, solid)
        di -= 0x140
        bp += 0x140
        if di < 0xc6c0:
            break


def at(release, steps):
    """When the fold's picture number `steps` is due, in ms."""
    return steps * 2000 // 70 if release == 'floppy' else steps * 6 * 4993 // 1000


def folds(movie, release):
    """The runs in the movie: hands (50 ms), 17 steps, hands (50 ms)."""
    frames = sorted(movie.glob('*.bmp'))
    lengths = [int(p.stem.split('-d')[1]) for p in frames]
    want = [50] + [at(release, n + 1) - at(release, n) for n in range(17)] + [50]
    found, i = [], 0
    while i + len(want) <= len(frames):
        if lengths[i:i + len(want)] == want:
            found.append(frames[i:i + len(want)])
            i += len(want)
        else:
            i += 1
    return found


def screen_of(path, colours):
    """The picture as a linear list of colour numbers."""
    with Image.open(path) as picture:
        data = picture.convert('RGB').tobytes()
    return [colours.setdefault(data[i:i + 3], len(colours)) for i in range(0, len(data), 3)]


def box(screen):
    return [screen[y * 320 + BOX[0]:y * 320 + BOX[2]] for y in range(BOX[1], BOX[3])]


def check_fold(frames):
    colours = {}
    shown = [screen_of(p, colours) for p in frames]
    old, new = shown[0], shown[-1]
    middle = shown[1 + 17 - 9]
    solid, dark, light = middle[159 * 320 + 92], middle[175 * 320 + 92], middle[175 * 320 + 93]
    if len({solid, dark, light}) != 3:
        return 'the ninth step is not the folded panel'
    if box(old) == box(new):
        return 'the menu did not change'
    screen = list(old)
    for n, step in enumerate(range(17, 0, -1), 1):
        draw_step(screen, old if step > 9 else new, step, solid, dark, light)
        wrong = sum(a != b for row, got in zip(box(screen), box(shown[n])) for a, b in zip(row, got))
        if wrong:
            return f'step {step}: {wrong} pixels are not the driver\'s'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    cd = (data / 'DNCDPRG.EXE').is_file()
    release = 'CD' if cd else 'floppy'
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    duke, stop = (179, 187) if cd else (171, 179)
    load, save = (179, 187) if cd else (187, 179)
    cases = {
        'talk': ('', f'wait 1500\nclick left 160 {duke}\nwait 3000\nclick left 160 {stop}\nwait 3000\nquit\n', 2),
        'lists': ('', f'wait 1500\nclick left 160 163\nwait 2000\nclick left 35 176\nwait 2000\n'
                      f'click left 160 {load}\nwait 2000\nclick left 160 195\nwait 2000\n'
                      f'click left 160 {save}\nwait 2000\nclick left 160 179\nwait 2000\nquit\n', 3),
        'cockpit': ('dune_test_cockpit=1\n', 'wait 3000\nclick left 160 163\nwait 3000\nquit\n', 2),
    }
    wrong, counted = [], 0
    for name, (more, script, expected) in cases.items():
        folder = out / name
        for sub in ('saves', 'frames', 'movie'):
            (folder / sub).mkdir(parents=True)
        (folder / 'input.script').write_text(script)
        config = folder / 'game.ini'
        config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                          'dune_no_music=1\ndune_real_time=true\n' + more +
                          f'savepath={folder}/saves\ndune_checkpoint_dir={folder}/frames\n'
                          f'dune_record={folder}/movie\ndune_input={folder}/input.script\n')
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
        log_path = folder / 'saves/dune-ios.log'
        for _ in range(5):  # the dummy video driver sometimes fails before the engine starts
            with (folder / 'stdout.log').open('w') as stream:
                result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                         '--no-fullscreen', f'--path={data}', 'dune:dune'],
                                        cwd=folder, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
            if result.returncode == 0 or log_path.is_file():
                break
        for audio in folder.rglob('audio.raw'):
            audio.unlink()
        log = log_path.read_text(errors='replace') if log_path.is_file() else ''
        if result.returncode:
            wrong.append(f'{name}: engine exit {result.returncode}')
        logged = log.count(f'Panel: {release} fold begins')
        found = folds(folder / 'movie', release)
        if logged != expected or len(found) != expected:
            wrong.append(f'{name}: {logged} folds logged and {len(found)} recorded, {expected} expected')
        for number, frames in enumerate(found, 1):
            problem = check_fold(frames)
            counted += 1
            if problem:
                wrong.append(f'{name}, fold {number}: {problem}')
    if wrong:
        print(f'FAIL panel fold ({release}): ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS panel fold ({release}): {counted} folds, each of their 17 steps as the driver draws it, over the '
          f'release\'s time; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
