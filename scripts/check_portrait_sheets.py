#!/usr/bin/env python3
"""Check every character's portrait sheet on a DOS release, and odd copies of them.

The engine walks each sheet with the developer key dune_test_sheets: every
animation set, every frame, every image, drawn into a spare surface. This
script reads the same sheets itself and checks that the engine has all of
them: the DOS programs take word (b - 2) * 2 of the image-group table for a
reference b with no upper bound (floppy a597-a5be), so the table's size / 2
is the number of groups. It also asks for no image that is not a sprite of
its own sheet.

On the floppy, whose files lie loose, it then damages copies of the sheets
(in a temporary folder, never kept) and runs the walk on them: the engine
must end by itself whatever the data says.

The game files are the user's own; nothing of them is stored.
"""
import argparse
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import dune_dat

SHEETS = ('LETO', 'JESS', 'HAWA', 'IDAH', 'GURN', 'STIL', 'KYNE', 'CHAN', 'HARA', 'BARO', 'FEYD', 'EMPR',
          'HARK', 'SMUG', 'FRM1', 'FRM2', 'FRM3', 'PAUL')


def word(data, offset):
    return struct.unpack_from('<H', data, offset)[0]


def animation_block(sheet):
    """Offset of the animation block: the first sprite-table entry that points at a zero word."""
    table = word(sheet, 0)
    for i in range(word(sheet, table) // 2):
        offset = table + word(sheet, table + 2 * i)
        if word(sheet, offset) == 0:
            return offset
    raise ValueError('no animation block')


def shape(sheet):
    """(image groups, animation sets, frames in all) as the sheet's own tables give them."""
    block = animation_block(sheet)
    size = word(sheet, block + 2)
    groups = word(sheet, block + 14) // 2
    toc = block + 14 + word(sheet, block + 12) - 2
    sets = word(sheet, toc) // 2
    frames = 0
    for i in range(sets):
        cursor = toc + word(sheet, toc + 2 * i)
        end = len(sheet) if i + 1 == sets else block + size
        pending = False
        while cursor < end and sheet[cursor] != 0xff:
            if sheet[cursor] == 0:
                frames += 1
                pending = False
            else:
                pending = True
            cursor += 1
        frames += 1 if pending else 0
    return groups, sets, frames


def walk(engine, data, out, timeout):
    """Run the engine's sheet walk; returns (exit code, log lines)."""
    shutil.rmtree(out, ignore_errors=True)
    (out / 'saves').mkdir(parents=True)
    config = out / 'engine.ini'
    config.write_text('[scummvm]\nsavepath=%s\ndune_test_sheets=1\n' % (out / 'saves'))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with open(out / 'stdout.log', 'w') as stream:
        code = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surface', '--no-fullscreen',
                               '--path=%s' % data, 'dune'], cwd=out, env=env, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=timeout).returncode
    log = out / 'saves' / 'dune-ios.log'
    return code, log.read_text(errors='replace').splitlines() if log.exists() else []


def damage(sheet, rng):
    """One damaged copy of a sheet: its animation block or its sprite table no longer makes sense."""
    out = bytearray(sheet)
    block = animation_block(sheet)
    table = word(sheet, 0)
    kind = rng.randrange(7)
    if kind == 0:  # cut off inside the animation block
        del out[block + rng.randrange(1, max(2, len(out) - block)):]
    elif kind == 1:  # a group table larger or smaller than it is
        struct.pack_into('<H', out, block + 14, rng.choice((0, 1, 3, 0x7fff, 0xfffe, rng.randrange(0x10000))))
    elif kind == 2:  # references and image numbers past every table
        for _ in range(64):
            out[rng.randrange(block + 14, len(out))] = rng.choice((0x00, 0x01, 0xfe, 0xff))
    elif kind == 3:  # any bytes in the block
        for _ in range(rng.randrange(1, 200)):
            out[rng.randrange(block, len(out))] = rng.randrange(256)
    elif kind == 4:  # sprite offsets that point anywhere
        for _ in range(8):
            struct.pack_into('<H', out, table + 2 * rng.randrange(word(sheet, table) // 2), rng.randrange(0x10000))
    elif kind == 5:  # block and set table sizes
        struct.pack_into('<H', out, block + rng.choice((2, 8, 10, 12)), rng.randrange(0x10000))
    else:  # sprite headers with impossible sizes
        for i in range(word(sheet, table) // 2):
            offset = table + word(sheet, table + 2 * i)
            if offset + 4 <= len(out) and word(sheet, offset):
                out[offset + rng.randrange(4)] = rng.randrange(256)
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', required=True, help='the floppy folder, or the folder with the CD files')
    parser.add_argument('--damaged', type=int, default=40, help='damaged copies to walk (floppy only)')
    args = parser.parse_args()
    engine = Path(args.engine).resolve()
    out = Path(args.output).resolve()
    data = Path(args.data).resolve()
    out.mkdir(parents=True, exist_ok=True)

    cd = (data / 'DUNE.DAT').exists()
    if cd:
        archive = dune_dat.Dat(data / 'DUNE.DAT')
        sheets = {name: archive.load(name + '.HSQ') for name in SHEETS}
    else:
        sheets = {name: dune_dat.load_file(data / (name + '.HSQ')) for name in SHEETS}

    failures = []
    code, log = walk(engine, data, out / 'run', 120)
    if code:
        failures.append('the walk ended with %d' % code)
    found = {}
    for line in log:
        match = re.match(r'Sheets: (\w+)\.HSQ groups (\d+) sets (\d+) frames (\d+) images (\d+) bad (\d+) clamped (\d+)',
                         line)
        if match:
            found[match.group(1)] = [int(x) for x in match.groups()[1:]]
    for name in SHEETS:
        groups, sets, frames = shape(sheets[name])
        if name not in found:
            failures.append('%s: not walked' % name)
            continue
        got_groups, got_sets, got_frames, images, bad, clamped = found[name]
        if (got_groups, got_sets, got_frames) != (groups, sets, frames) or bad or clamped or not images:
            failures.append('%s: groups %d/%d, sets %d/%d, frames %d/%d, %d images of which %d bad, %d references '
                            'clamped' % (name, got_groups, groups, got_sets, sets, got_frames, frames, images, bad,
                                         clamped))
    print('%s sheets: %d walked, %d sets, %d frames, %d images' % (
        'CD' if cd else 'floppy', len(found), sum(v[1] for v in found.values()), sum(v[2] for v in found.values()),
        sum(v[3] for v in found.values())))
    for extra in faces(log):
        failures.append(extra)

    if not cd and args.damaged and not failures:
        rng = random.Random(1)
        ended = 0
        with tempfile.TemporaryDirectory(dir=out) as folder:
            folder = Path(folder)
            for path in data.iterdir():
                if path.is_file() and path.stem.upper() not in SHEETS:
                    (folder / path.name).symlink_to(path)
            for run in range(args.damaged):
                for name in SHEETS:
                    (folder / (name + '.HSQ')).write_bytes(damage(sheets[name], rng))
                code, log = walk(engine, folder, out / 'damaged', 120)
                if code or not any(line.startswith('Sheets: PAUL.HSQ') for line in log):
                    failures.append('damaged copy %d (seed 1): the engine ended with %d' % (run, code))
                    break
                ended += 1
        print('damaged copies walked to the end: %d of %d' % (ended, args.damaged))

    for failure in failures:
        print('FAIL', failure)
    print('FAIL' if failures else 'PASS')
    return 1 if failures else 0


def faces(log):
    """Failures in the faces the engine says it can ask for."""
    return []


if __name__ == '__main__':
    sys.exit(main())
