#!/usr/bin/env python3
"""Check which 2D touch mode the engine leaves in effect for a phone backend.

ScummVM's phone backends default 2D games to "touchpad", and their options
dialog writes that default back into the general settings on every OK. So the
engine asks for "direct" unless the game's own section holds a mode, or the
general one holds a mode other than "touchpad". The developer key
dune_test_touch_options changes the game's mode as the running game's options
do. This runs the desktop engine and reads its log; it does not show that a
backend reads the key (that is a phone or simulator run).
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

KEY = 'touch_mode_2d_games'
# name: (general value, game's value, options chosen while running, expected lines)
CASES = {
    'no-choice': (None, None, '', ['direct']),
    'general-touchpad-is-no-choice': ('touchpad', None, '', ['direct']),
    'general-direct': ('direct', None, '', ['direct']),
    'general-mouse': ('mouse', None, '', ['mouse']),
    'game-touchpad': (None, 'touchpad', '', ['touchpad']),
    'game-direct-over-general': ('touchpad', 'direct', '', ['direct']),
    'options-while-running': ('touchpad', None, 'touchpad,default,mouse,default',
                              ['direct', 'touchpad', 'direct', 'mouse', 'direct']),
    'options-general-kept': ('gamepad', 'touchpad', 'default', ['touchpad', 'gamepad']),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy release')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    wrong = []
    for name, (general, game, options, expected) in CASES.items():
        case = out / name
        saves = case / 'saves'
        saves.mkdir(parents=True)
        (case / 'input.script').write_text('wait 500\nquit\n')
        lines = ['[scummvm]', 'mute=true', 'dune_no_music=1', 'dune_intro_start=99', 'dune_floppy_start=99',
                 f'savepath={saves}', f'dune_input={case / "input.script"}']
        if general:
            lines.append(f'{KEY}={general}')
        if options:
            lines.append(f'dune_test_touch_options={options}')
        lines += ['', '[dune]', 'engineid=dune', 'gameid=dune', f'path={data}']
        if game:
            lines.append(f'{KEY}={game}')
        (case / 'game.ini').write_text('\n'.join(lines) + '\n')
        with (case / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(case / 'game.ini'), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', 'dune'],
                                    cwd=case, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        log = (saves / 'dune-ios.log').read_text(errors='replace') if (saves / 'dune-ios.log').is_file() else ''
        got = [line.rsplit("'", 2)[1] for line in log.splitlines() if line.startswith('Touch: ')]
        # An options line quotes the word chosen first, then the mode in effect.
        if result.returncode or got != expected:
            wrong.append(f'{name}: engine exit {result.returncode}, modes {got}, expected {expected}')
    if wrong:
        print('FAIL touch mode: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS touch mode: {len(CASES)} cases; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
