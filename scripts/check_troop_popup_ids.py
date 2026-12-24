#!/usr/bin/env python3
"""Check the map's troop popup against the COMMAND strings of the DOS releases.

The original's popup asks for 1-based COMMAND ids (DOS CD seg000:7919-7983,
DOS floppy 863f-86ac): the header is "Settled in" or "Going to" (a moving
troop), the status is "Repairing" (bit 0x200 of the troop's word 0x10) or
"Inactive" (bit 0x100 clear, or speech bits 0x30 of word 0x12). The engine's
command table is 0-based, so the ids are passed minus one. This check reads
the strings from the data (the CD's DUNE.DAT and the floppy's COMMAND1.HSQ)
and the ids that engine/map.cpp uses for each release, and fails when they
name other strings. It reads the source and the data; it does not run the
engine. The original's ids are those of the code above (read, not run).
"""
import argparse
from pathlib import Path
import re
import sys

import dune_dat

EXPECTED = {'Settled in': None, 'Going to': None, 'Repairing': None, 'Inactive': None}
# name in map.cpp -> the string the original shows for it
ROLES = {'settledCmd': 'Settled in', 'movingCmd': 'Going to', 'repairingCmd': 'Repairing', 'inactiveCmd': 'Inactive'}
# the original's 1-based ids (CD, floppy) for the same roles
ORIGINAL = {
    'cd': {'settledCmd': 0x3a, 'movingCmd': 0x3b, 'repairingCmd': 0x3f, 'inactiveCmd': 0x40},
    'floppy': {'settledCmd': 0x30, 'movingCmd': 0x31, 'repairingCmd': 0x35, 'inactiveCmd': 0x36},
}
LINE = re.compile(r'const uint16 (\w+) = dosCd \? (0x[0-9a-fA-F]+) : _world\.dosFloppy\(\) \? '
                  r'(0x[0-9a-fA-F]+) : (0x[0-9a-fA-F]+);')


def strings_of(data):
    count = int.from_bytes(data[0:2], 'little') // 2
    out = []
    for i in range(count):
        start = int.from_bytes(data[2 * i:2 * i + 2], 'little')
        end = start
        while end < len(data) and data[end] != 0xff:
            end += 1
        out.append(data[start:end].decode('latin1', 'replace'))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT')
    parser.add_argument('--floppy-data', type=Path, required=True, help='folder with COMMAND1.HSQ')
    parser.add_argument('--source', type=Path, required=True, help='engines/dune/map.cpp')
    args = parser.parse_args()
    source = args.source.read_text()
    found = {'cd': {}, 'floppy': {}}
    for name, cd, floppy, _ in LINE.findall(source):
        found['cd'][name] = int(cd, 16)
        found['floppy'][name] = int(floppy, 16)
    wrong = []
    for name in ROLES:
        if name not in found['cd']:
            wrong.append(f'map.cpp has no release ids for {name}')
    tables = {
        'cd': strings_of(dune_dat.Dat(str(args.cd_data / 'DUNE.DAT')).load('COMMAND1.HSQ')),
        'floppy': strings_of(dune_dat.load_file(str(args.floppy_data / 'COMMAND1.HSQ'))),
    }
    for release, table in tables.items():
        for name, role in ROLES.items():
            if name not in found[release]:
                continue
            index = found[release][name]
            if index >= len(table) or table[index] != role:
                wrong.append(f'{release} {name}: index {index:#x} is {table[index] if index < len(table) else "missing"!r}, '
                             f'expected {role!r}')
            # the ids the original asks for, minus one, must name the same string
            original = ORIGINAL[release][name] - 1
            if original != index:
                wrong.append(f'{release} {name}: index {index:#x}, the original\'s id {ORIGINAL[release][name]:#x} is {original:#x}')
    if wrong:
        print('FAIL troop popup ids: ' + '; '.join(wrong), file=sys.stderr)
        return 1
    print('PASS troop popup ids: header and status ids of the DOS CD and the DOS floppy name the original\'s strings')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
