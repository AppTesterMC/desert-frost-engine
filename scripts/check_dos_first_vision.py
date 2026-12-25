#!/usr/bin/env python3
"""Check the pause between Paul's first vision in the desert and its dream.

At phase 0x14, alone in the desert, 1000 ticks without input bring the first
vision; it sets the idle count to 0x32 and the dream comes at 0x1c2, 400
ticks (2 s) later (floppy 2e8c-2eb9 and 2e75, CD 2ba1-2bce and 2b8a). A
new-game save of the engine is patched to phase 0x14 (a constructed state),
Paul walks out of the palace and waits, in real time
(tests/regression/dos-first-vision.script). Expected: the dream is not up one
second after the vision and is up after it.

--data takes the CD folder or a floppy folder.
"""
import argparse
from pathlib import Path
import sys

import dune_save_patch
from check_dos_desert_harvesters import run

LINES = ('Desert: Paul walks out of place 0', 'Vision: the first dream comes in 400 ticks',
         'checkpoint waiting', 'Vision: the dream, troop', 'checkpoint dreaming')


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
    save_script, wait_script = out / 'save.script', out / 'wait.script'
    text = (regression / 'cd-desert-save.script').read_text()
    wait = (regression / 'dos-first-vision.script').read_text()
    if not cd:
        text = text.replace('click left 160 187      # SAVE GAME', 'click left 160 179      # SAVE GAME')
        wait = wait.replace('click left 160 179      # LOAD GAME', 'click left 160 187      # LOAD GAME')
    save_script.write_text(text)
    wait_script.write_text(wait)
    prefix = 'DUNE37S' if cd else 'DUNE21S'
    wrong = []
    code = run(engine, data, save_script, out, 'save', False)
    saved = out / 'saves' / f'{prefix}2.SAV'
    if code or not saved.is_file():
        wrong.append(f'no new-game save (exit {code})')
    else:
        packed = saved.read_bytes()
        body = bytearray(dune_save_patch.unpack(packed))
        body[len(body) - (4705 if cd else 4718) + 0x2a] = 0x14  # the phase of the first vision
        (out / 'saves' / f'{prefix}1.SAV').write_bytes(dune_save_patch.pack(body, packed))
        code = run(engine, data, wait_script, out, 'wait', True)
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
        print('FAIL first vision: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS first vision: the dream comes after the pause; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
