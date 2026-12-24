#!/usr/bin/env python3
"""Check the DOS rows and arrows of a worm ride to a point of the desert.

A new-game save of the engine is patched to phase 0x4f (a constructed state);
Paul walks out of the palace, calls a worm and rides to a point of the worm
map, in real time (tests/regression/dos-worm-flight.script). Expected, from
the original (CD 2fd7-301d and 4944, floppy 327b-32c1 and 51c7; the rows also
in the capture worm-ride-cd/cdw-12-t12): the free flight's three rows while
the ride can be steered, TOWARDS NEAREST PLACE homes on a place with SKIP TO
DESTINATION and CHANGE DESTINATION, and the ride ends there.

--data takes the CD folder or a floppy folder.
"""
import argparse
from pathlib import Path
import sys

import dune_save_patch
from check_dos_desert_harvesters import run

LINES = (
    'Travel: riding a worm to -2',
    'Flight rows: [BACK TO STARTING POINT] [TOWARDS NEAREST PLACE] [CHANGE DESTINATION]',
    'Flight: steering, heading',
    'Flight: TOWARDS NEAREST PLACE, place 0',
    'Flight rows: [SKIP TO DESTINATION] [CHANGE DESTINATION]',
    'Flight: place 0 -> 0',
    'checkpoint arrived',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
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
    ride = (regression / 'dos-worm-flight.script').read_text()
    if not cd:
        text = text.replace('click left 160 187      # SAVE GAME', 'click left 160 179      # SAVE GAME')
        ride = ride.replace('click left 160 179      # LOAD GAME', 'click left 160 187      # LOAD GAME')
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
        body[len(body) - (4705 if cd else 4718) + 0x2a] = 0x4f  # the worm phase
        (out / 'saves' / f'{prefix}1.SAV').write_bytes(dune_save_patch.pack(body, packed))
        code = run(engine, data, ride_script, out, 'ride', True)
        path = out / 'saves' / 'dune-ios.log'
        log = path.read_text(errors='replace') if path.is_file() else ''
        if code:
            wrong.append(f'engine exit {code}')
        position = 0
        for part in LINES:
            found = log.find(part, position)
            if found < 0:
                wrong.append(f'missing or out of order: {part}')
                break
            position = found + len(part)
    if wrong:
        print('FAIL worm flight: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS worm flight ({"CD" if cd else "floppy"}): steered, sent home and arrived; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
