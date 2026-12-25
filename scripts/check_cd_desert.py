#!/usr/bin/env python3
"""Check the DOS CD's open desert.

A new game walks out of the palace (tests/regression/cd-desert.script; no
save and no setup). The CD draws the desert as a painted picture chosen from
the position (draw_room_scene 37eb -> 380c-388a): due south of the palace
DP0, DP2 and DP3 for the first three fine steps (ds:1972 base 0x72), then,
past the palace's four pictures and off its longitude, one of DN20-DN38 by a
hash of the position. The command rows outside a place end with Mixer Panel
(2faa-2fd5 -> 2fa3). The expectations come from the CD's code; the first
picture (DP0) and the rows also match the original's capture
worm-ride-cd/cdw-01-desert.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROWS = 'Room rows: [SEE DUNE MAP] [CALL A WORM greyed] [WAIT FOR EVENING] [Mixer Panel]'
PICTURES = (
    'Desert: Paul walks out of place 0',
    'Desert: picture DP0.HSQ',
    ROWS,
    'Desert: picture DP2.HSQ',
    'Desert: picture DP3.HSQ',
    'Desert: picture DN',
    'Command selected: Mixer Panel',
)


def run(engine, data, script, out):
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log = out / 'saves' / 'dune-ios.log'
    for _ in range(5):  # the dummy video driver sometimes fails before the engine starts
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
        if result.returncode == 0 or log.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    return result.returncode, log.read_text(errors='replace') if log.is_file() else ''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    code, log = run(engine, data, root / 'tests/regression/cd-desert.script', out)
    wrong = []
    if code:
        wrong.append(f'engine exit {code}')
    position = 0
    for part in PICTURES:
        found = log.find(part, position)
        if found < 0:
            wrong.append(f'missing or out of order: {part}')
            break
        position = found + len(part)
    if wrong:
        print('FAIL cd desert: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS cd desert: the painted pictures of the position and Mixer Panel; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
