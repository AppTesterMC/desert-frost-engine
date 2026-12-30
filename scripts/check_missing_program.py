#!/usr/bin/env python3
"""A DOS copy without its program says so at once; a whole copy starts.

ScummVM recognises the game by DUNES.HSQ or DUNE.DAT alone. Without
DUNEPRG.EXE (floppy) or DNCDPRG.EXE (CD) the opening used to play to its end,
and then there was no place, person or story.

usage: check_missing_program.py ENGINE OUTPUT --floppy DIR --cd DIR

The game files are the user's own: they are linked into OUTPUT, not copied.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def start(engine, folder, name, program, program_name, other, extra_program=None):
    """Run with the program absent, broken, or whole; the engine's log."""
    out = folder / name
    data, saves = out / 'data', out / 'saves'
    data.mkdir(parents=True)
    saves.mkdir()
    for path in other:
        (data / path.name).symlink_to(path)
    if program is not None:
        if isinstance(program, bytes):
            (data / program_name).write_bytes(program)
        else:
            (data / program_name).symlink_to(program)
    if extra_program is not None:
        (data / extra_program.name).symlink_to(extra_program)
    config = '[scummvm]\nsavepath=%s\n' % saves
    if name == 'cd-both-programs':
        script = out / 'input.script'
        script.write_text('wait 1500\nquit\n')
        config += 'dune_input=%s\ndune_intro_start=99\ndune_skip_cd_story=1\n' % script
    (out / 'engine.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    command = [str(engine), '-c', str(out / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
               '--path=%s' % data, 'dune']
    with open(out / 'stdout.log', 'w') as stream:
        try:
            subprocess.run(command, cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=8)
        except subprocess.TimeoutExpired:
            pass  # the opening plays, or ScummVM's window with the message waits
    log = saves / 'dune-ios.log'
    return log.read_text(errors='replace') if log.exists() else ''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--floppy', type=Path, required=True)
    parser.add_argument('--cd', type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True)
    failures = 0
    sources = [('floppy', args.floppy.resolve(), 'DUNEPRG.EXE'), ('cd', args.cd.resolve(), 'DNCDPRG.EXE')]
    signature = bytes.fromhex('000002000a2080012000000a')
    for index, (edition, source, program) in enumerate(sources):
        opposite_source, opposite_name = sources[1 - index][1:]
        other = [p for p in source.iterdir() if p.is_file() and p.name.upper() not in ('DUNEPRG.EXE', 'DNCDPRG.EXE') and p.suffix.upper() != '.SAV']
        whole = next(p for p in source.iterdir() if p.name.upper() == program)
        opposite = next(p for p in opposite_source.iterdir() if p.name.upper() == opposite_name)
        cases = [('missing', None, None, True), ('signature-only', signature, None, True),
                 ('wrong-edition', opposite, None, True), ('whole', whole, None, False),
                 ('both-programs', whole, opposite, False)]
        for case, given, extra, refused in cases:
            log = start(args.engine.resolve(), args.output, '%s-%s' % (edition, case), given, program, other, extra)
            said = 'ERROR: %s is missing' % program in log
            opening = 'Graphics initialized' in log
            good = (said and not opening) if refused else (opening and not said)
            if edition == 'cd' and case == 'both-programs':
                good = good and 'World: initial data from DNCDPRG.EXE' in log
            print('%s missing program: %s, %s: %s' % ('PASS' if good else 'FAIL', edition, case,
                  'refused at startup' if refused else 'the game starts'))
            failures += not good
    print('missing program: %s' % ('all passed' if not failures else '%d check(s) failed' % failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
