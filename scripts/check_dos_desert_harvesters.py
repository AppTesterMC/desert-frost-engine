#!/usr/bin/env python3
"""Check the harvesters that stand in the DOS open desert (CD 4d06, floppy 56de).

The engine starts a new game and saves it (tests/regression/
cd-desert-save.script). A copy is then patched into a constructed state (not
one the original made): the palace holds two spare harvesters (place byte
0x14) and troop 30 mines spice there with one (occupation 0, equipment 0x80);
Gurney travels with Paul (ds:1152, ds:10, his record's byte 15), so there is
somebody to talk to. The engine loads it and Paul walks out on foot and south
(cd-desert-harvester.script), in real time. Expected, from the original's code
(read, not replayed in it): on the first step a harvester that works (the
first as many steps as there are mining troops), on the second a parked one,
on the third none. At the first step Paul talks with Gurney for two pages:
the harvester's sound and animation start once, when the view is first drawn,
and not again with each page.

--data takes the CD folder (DUNE.DAT, DNCDPRG.EXE) or a floppy folder; the
floppy's globe menu has SAVE GAME and LOAD GAME the other way round.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops

import dune_save_patch

# (ds offset, byte): the palace's spare harvesters and first troop; troop 30's
# next troop, occupation, place word and equipment.
PATCH = ((0x114, 0x02), (0x109, 0x1e), (0xbba, 0x00), (0xbbc, 0x00), (0xbbd, 0x00), (0xbbe, 0x01), (0xbd2, 0x80),
         # Gurney (character 4) following.
         (0x10, 0x10), (0x1152, 0x04), (0x1027, 0x40))
# Put after the first step: a talk with Gurney, two pages, and STOP TALKING.
TALK = ('click left 160 %d      # Gurney HALLECK\nwait 3000\n'
        'click left 160 80       # next page\nwait 1500\n'
        'click left 160 80       # next page\nwait 1500\n'
        'checkpoint talk\n'
        'click left 160 187      # STOP TALKING\nwait 1500\n')
LINES = (
    'Desert: Paul walks out of place 0',
    'Desert: a harvester at step 1 (2 spare, 1 mining), working',
    'checkpoint step-1-later',
    'Desert: a harvester at step 2 (2 spare, 1 mining)\n',
    'checkpoint step-2',
    'checkpoint step-3',
)


def run(engine, data, script, out, name, real_time, more=''):
    config = out / f'{name}.ini'
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\n' + ('dune_real_time=true\n' if real_time else '') + more +
                      'savepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log = out / 'saves' / 'dune-ios.log'
    log.unlink(missing_ok=True)
    for _ in range(5):  # the dummy video driver sometimes fails before the engine starts
        with (out / f'{name}.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
        if result.returncode == 0 or log.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--data', type=Path, required=True, help='the CD or a floppy data folder')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    regression = Path(__file__).resolve().parents[1] / 'tests/regression'
    engine, data = args.engine.resolve(strict=True), args.data.resolve(strict=True)
    cd = (data / 'DNCDPRG.EXE').exists()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    save_script, walk_script = out / 'save.script', out / 'walk.script'
    text = (regression / 'cd-desert-save.script').read_text()
    walk = (regression / 'cd-desert-harvester.script').read_text()
    if not cd:
        text = text.replace('click left 160 187      # SAVE GAME', 'click left 160 179      # SAVE GAME')
        walk = walk.replace('click left 160 179      # LOAD GAME', 'click left 160 187      # LOAD GAME')
    # The CD's desert has one row more (Mixer Panel) above the name.
    walk = walk.replace('checkpoint step-1-later\n', 'checkpoint step-1-later\n' + TALK % (195 if cd else 187))
    save_script.write_text(text)
    walk_script.write_text(walk)
    prefix = 'DUNE37S' if cd else 'DUNE21S'
    wrong = []
    log = ''
    code = run(engine, data, save_script, out, 'save', False)
    saved = out / 'saves' / f'{prefix}2.SAV'
    if code or not saved.is_file():
        wrong.append(f'no new-game save (exit {code})')
    else:
        packed = saved.read_bytes()
        body = bytearray(dune_save_patch.unpack(packed))
        base = len(body) - (4705 if cd else 4718)
        for offset, value in PATCH:
            body[base + offset] = value
        (out / 'saves' / f'{prefix}1.SAV').write_bytes(dune_save_patch.pack(body, packed))
        code = run(engine, data, walk_script, out, 'walk', True)
        path = out / 'saves' / 'dune-ios.log'
        log = path.read_text(errors='replace') if path.is_file() else ''
        if code:
            wrong.append(f'engine exit {code}')
        position = 0
        for part in LINES:
            found = log.find(part, position)
            if found < 0:
                wrong.append(f'missing or out of order: {part.strip()}')
                break
            position = found + len(part)
        steps = {line for line in log.splitlines() if line.startswith('Desert: a harvester at step')}
        if len(steps) != 2:
            wrong.append('a harvester on a step without one')
        if 'Conversation: character 4' not in log:
            wrong.append('no talk with Gurney')
        starts = log.count("Desert: the harvester's sound starts")
        if starts != 1:
            wrong.append(f'the harvester\'s sound and animation started {starts} times, not once')
        frames = [out / 'frames' / f'{name}.png' for name in ('step-1', 'step-1-later')]
        if all(f.is_file() for f in frames):
            moved = ImageChops.difference(Image.open(frames[0]).convert('RGB'),
                                          Image.open(frames[1]).convert('RGB')).getbbox()
            # The working harvester's animation rectangle from (9, 41).
            if not moved or moved[0] < 9 or moved[1] < 41 or moved[2] > 182 or moved[3] > 152:
                wrong.append(f'the working harvester does not move in its place ({moved})')
        else:
            wrong.append('no pictures of the walk')
    if wrong:
        print('FAIL desert harvesters: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS desert harvesters ({"CD" if cd else "floppy"}): working, parked, none; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
