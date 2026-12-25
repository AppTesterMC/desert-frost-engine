#!/usr/bin/env python3
"""Check that the DOS sky goes on changing from a flight into the arrival.

A period that passes in flight arms the sky's blend (floppy 3b7b, CD 38e1:
0x40 steps of 0x10 ticks) and the arrival does not rewrite colours that are
already blending toward its record (3b13 / 388d). A new-game save of the
engine is patched to phase 0x4f and game time 0x0a (a constructed state); Paul
rides a worm into the desert, homes and skips, so that the period passes in
the skipped stretch (tests/regression/dos-flight-sky.script). Expected: the
blend is armed before the arrival, ends after it, and the arrival's sky is
still changing when first seen.

--data takes the CD folder or a floppy folder.
"""
import argparse
from pathlib import Path
import sys

from PIL import Image, ImageChops

import dune_save_patch
from check_dos_desert_harvesters import run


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
    save_script, ride_script = out / 'save.script', out / 'ride.script'
    text = (regression / 'cd-desert-save.script').read_text()
    ride = (regression / 'dos-flight-sky.script').read_text()
    if not cd:
        text = text.replace('click left 160 187      # SAVE GAME', 'click left 160 179      # SAVE GAME')
        ride = ride.replace('click left 160 179      # LOAD GAME', 'click left 160 187      # LOAD GAME')
        # The floppy's cells take 0.64 s, the CD's 3.83 s.
        ride = ride.replace('wait 50000 ', 'wait 14000 ')
    save_script.write_text(text)
    ride_script.write_text(ride)
    prefix = 'DUNE37S' if cd else 'DUNE21S'
    wrong = []
    code = run(engine, data, save_script, out, 'save', False)
    saved = out / 'saves' / f'{prefix}2.SAV'
    if code or not saved.is_file():
        wrong.append(f'no new-game save (exit {code})')
    else:
        packed = saved.read_bytes()
        body = bytearray(dune_save_patch.unpack(packed))
        base = len(body) - (4705 if cd else 4718)
        body[base + 0x2a] = 0x4f  # the worm phase
        body[base + 0x02] = 0x0a  # the period before the sunset record
        (out / 'saves' / f'{prefix}1.SAV').write_bytes(dune_save_patch.pack(body, packed))
        code = run(engine, data, ride_script, out, 'ride', True)
        path = out / 'saves' / 'dune-ios.log'
        log = path.read_text(errors='replace') if path.is_file() else ''
        if code:
            wrong.append(f'engine exit {code}')
        position = 0
        for part in ('Travel: riding a worm', 'Sky: blending to record', 'Flight: place 0 -> 0', 'Sky: record'):
            found = log.find(part, position)
            if found < 0:
                wrong.append(f'missing or out of order: {part}')
                break
            position = found + len(part)
        frames = [out / 'frames' / f'{name}.png' for name in ('arrived', 'later')]
        if all(f.is_file() for f in frames):
            first, last = (Image.open(f).convert('RGB').crop((0, 0, 320, 40)) for f in frames)
            if not ImageChops.difference(first, last).getbbox():
                wrong.append('the arrival shows the new light at once')
        else:
            wrong.append('no pictures of the arrival')
    if wrong:
        print('FAIL flight sky: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS flight sky ({"CD" if cd else "floppy"}): the blend goes on into the arrival; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
