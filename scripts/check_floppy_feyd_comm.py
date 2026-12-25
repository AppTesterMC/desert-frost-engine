#!/usr/bin/env python3
"""Compare a retained original chapter-18 COMM route with the floppy engine.

The starting and final saves are original-game fixtures supplied separately;
this repository does not contain them. The input sequence uses ordinary
player clicks. At the final room scan only, the original's captured RNG word
is supplied to the engine, so this is not an uninterrupted RNG comparison.
"""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys

import dune_save_patch
from check_dos_desert_harvesters import run

START_SHA256 = '2f8b9219565796b33e14dc68854c1ed12faf48c013dc8d22964757408b653d8a'
FINAL_SHA256 = 'b8baa210a52ef604c879cc917fc78ca97edee915c5527c5b9574652e86e3529c'
LINES = (
    'Dialogue: entry 938, condition 116, sentence 148, action 12,',
    'COMM: message from person 10 (variant 40)',
    'Dialogue: entry 942, condition 24, sentence 149, action 6,',
    'Command selected: VIEW NEW MESSAGES',
    'COMM: message from person 10, variant 40',
    'Dialogue: entry 3024, condition 416, sentence 120, action 0,',
    'Room: character 2 speaks on entry',
    'Dialogue: entry 1084, condition 142, sentence 179, action 0,',
    'Talk command: STOP TALKING',
    'Saves: DUNE21S1.SAV written',
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(path):
    body = dune_save_patch.unpack(path.read_bytes())
    ds = body[-4718:]
    count = ds[0xc8]
    if count > 10:
        raise ValueError('invalid COMM count in floppy save')
    record = 0x317f + 0xa2 + 938
    return {
        'clock': int.from_bytes(ds[2:4], 'little'),
        'room': ds[11], 'phase': ds[0x2a], 'jessicaRoom': ds[0xfe8],
        'commCount': count, 'unread': ds[0xc9],
        'commList': [int.from_bytes(ds[0x1177 + 2*i:0x1179 + 2*i], 'little') for i in range(count)],
        'senderVariant': ds[0x11c1], 'dialogueRecord': body[record:record+4].hex(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True, help='original floppy game data')
    parser.add_argument('--start-save', type=Path, required=True, help='retained original chapter-18 starting Log 1')
    parser.add_argument('--native-final-save', type=Path, required=True, help='retained original Log 1 after the same route')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained evidence')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    data = args.data.resolve(strict=True)
    start = args.start_save.resolve(strict=True)
    native = args.native_final_save.resolve(strict=True)
    if digest(start) != START_SHA256 or digest(native) != FINAL_SHA256:
        parser.error('the supplied saves do not match the retained original chapter-18 fixtures')
    if not (data / 'DUNEPRG.EXE').is_file():
        parser.error('--data must contain the original floppy DUNEPRG.EXE')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    saved = out / 'saves/DUNE21S1.SAV'
    shutil.copyfile(start, saved)
    script = Path(__file__).resolve().parents[1] / 'tests/regression/floppy-feyd-ch18.script'
    more = ('dune_room_scans=1\ndune_scene_scripts=1\n'
            'dune_test_comm_scan_rng=33656\ndune_test_comm_scan_probe=true\n')
    code = run(engine, data, script, out, 'chapter18', True, more)
    log_path = out / 'saves/dune-ios.log'
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    failures = []
    if code:
        failures.append('engine exited %s' % code)
    position = 0
    for expected in LINES:
        index = log.find(expected, position)
        if index < 0:
            failures.append('missing or out of order: %s' % expected)
            break
        position = index + len(expected)
    if not saved.is_file() or digest(saved) == START_SHA256:
        failures.append('the route did not write the final save')
    else:
        actual, expected = fields(saved), fields(native)
        for name in expected:
            if actual[name] != expected[name]:
                failures.append('%s differs: engine %r, original %r' % (name, actual[name], expected[name]))
    if failures:
        print('FAIL floppy Feyd COMM: %s; evidence: %s' % ('; '.join(failures), out), file=sys.stderr)
        return 1
    print('PASS floppy Feyd COMM: selected branches and specified saved fields match the original; '
          'room-scan RNG supplied from original trace; evidence: %s' % out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
