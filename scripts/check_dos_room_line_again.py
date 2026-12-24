#!/usr/bin/env python3
"""A room line without bit 0x20 comes again on DOS (floppy a79b, CD 9f8b).

Replays the original's chapter-3 route from its chapter-2 save up to the
equipment room, where a follower's line (DIALOGUE entry 728, byte 0 = 0x00)
plays, closes the talk, steps out and in again. The line must play twice.

Usage: check_dos_room_line_again.py ENGINE OUTPUT_DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

UP, DOWN, ROW1, ROW2, ROW3, ROW5, VIEW = ('275 164', '275 189', '160 163', '160 171', '160 179',
                                          '160 195', '160 80')


def route():
    script = ['wait 4000', 'key ESC', 'wait 4000', 'key ESC', 'wait 15000', 'wait 500']
    # (point, wait after), as the original's recorded chapter-3 input.
    steps = [(ROW1, 3000), ('35 176', 3000), ('160 187', 2000), (ROW1, 5000), (ROW1, 3000), (ROW1, 3000),
             (DOWN, 3000), (DOWN, 3500), (ROW2, 3000), ('155 59', 35542), (UP, 3500), (ROW2, 2500),
             (ROW2, 2500), (VIEW, 2500), (ROW2, 3000), (ROW2, 2500), (ROW1, 2500), (ROW5, 3000),
             (DOWN, 3500), (ROW2, 3000), ('142 106', 23920), (UP, 3500), (ROW2, 2500), (ROW2, 2500),
             (VIEW, 2500), (ROW2, 3000), (ROW2, 2500), (ROW1, 2500), (ROW5, 3000)]
    steps += [(ROW1, 3000)] * 14
    steps += [(ROW5, 3000), (DOWN, 3500), (ROW2, 3000), ('141 89', 19424), (UP, 2500), (UP, 2500),
              (UP, 2500), (UP, 3000), (ROW2, 2500), (VIEW, 2500), (VIEW, 2500), (VIEW, 2500),
              (VIEW, 2500), (UP, 3000), (ROW3, 2500), (ROW2, 2500), (VIEW, 2500), (DOWN, 3000),
              (DOWN, 3000), (DOWN, 3000), (DOWN, 3000)]
    for point, wait in steps:
        script += ['click left %s' % point, 'wait %d' % wait]
    # The compass ends the talk and moves; a tap on the view would go on to the
    # next line, which moves the chapter on.
    script += ['checkpoint first', 'click left ' + UP, 'wait 3000', 'click left ' + DOWN, 'wait 3000',
               'checkpoint again', 'quit']
    return script


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    saves = harness.captures() / 'chapters/ch02/saves'
    if not saves.is_dir():
        print('SKIP room line again: no chapter-2 save of the original (%s)' % saves)
        return
    log, _ = harness.run(sys.argv[1], sys.argv[2], 'floppy', route(),
                         ['dune_real_time=true', 'dune_room_rotations=54,117,30', 'dune_room_scans=1',
                          'dune_scene_scripts=1'], saves=saves)
    count = log.count('Dialogue: entry 728,')
    if count != 2:
        raise SystemExit('FAIL room line again: entry 728 played %d time(s), expected 2' % count)
    print('PASS room line again: entry 728 played on both visits to the equipment room')


main()
