#!/usr/bin/env python3
"""Run a given engine binary headless with a scripted input, for the r5 checks."""
import os
import shutil
import subprocess
from pathlib import Path

HOME = Path.home()


def data_dir(release):
    if release == 'cd':
        return Path(os.environ.get('DUNE_DATA_CD', HOME / 'Cryogenic-local/data'))
    return Path(os.environ.get('DUNE_DATA_FLOPPY', HOME / 'Cryogenic-local/data/floppy'))


def captures():
    return Path(os.environ.get('DUNE_REFERENCE_CAPTURES', HOME / 'Dune-DOS-reference/captures'))


def run(engine, out, release, script, config=(), saves=None, seconds=400):
    """Play @script (a list of input lines) and return (log text, frames folder)."""
    engine, out = Path(engine).resolve(), Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise FileExistsError('Refusing to overwrite existing test output: %s' % out)
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    if saves:
        for pattern in ('DUNE21S*.SAV', 'DUNE37S*.SAV'):
            for f in Path(saves).glob(pattern):
                shutil.copy(f, out / 'saves' / f.name)
    (out / 'input.script').write_text(''.join(line + '\n' for line in script))
    lines = ['[scummvm]', 'savepath=%s' % (out / 'saves'), 'dune_input=%s' % (out / 'input.script'),
             'dune_checkpoint_dir=%s' % (out / 'frames'), 'dune_rng_seed=1', 'dune_no_music=1'] + list(config)
    (out / 'engine.ini').write_text(''.join(line + '\n' for line in lines))
    with open(out / 'stdout.log', 'w') as log:
        subprocess.run(['perl', '-e', 'alarm shift; exec @ARGV', '--', str(seconds), str(engine),
                        '-c', str(out / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                        '--path=%s' % data_dir(release), 'dune'], cwd=engine.parent,
                       env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy'),
                       stdout=log, stderr=subprocess.STDOUT, check=False)
    path = out / 'saves/dune-ios.log'
    return (path.read_text(errors='replace') if path.exists() else ''), out / 'frames'
