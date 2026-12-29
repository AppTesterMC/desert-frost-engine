#!/usr/bin/env python3
"""The people's room lines on DOS.

A room line without bit 0x20 comes again (floppy a79b, CD 9f8b). Replays the original's chapter-3 route from its chapter-2 save up to the
equipment room, where a follower's line (DIALOGUE entry 728, byte 0 = 0x00)
plays, closes the talk, steps out and in again. The line must play twice.

A follower who cannot travel (Jessica) leaves Paul at every departure, one by
worm from the open desert too (floppy 4f5b -> 432f, CD 474b -> 40d5): a new
game patched to have her following walks out of the palace and calls a worm.
She must say "I'm staying here" and stay in the desert. A save of an earlier
engine that still has her with Paul in a sietch must let him leave the room her
"Wait Paul, I want to stay here." guards (both releases).

Usage: check_dos_room_line_again.py ENGINE OUTPUT_DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness
import dune_save_patch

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


SKIP_INTRO = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']
# Jessica with Paul: ds:10, her record's flags (ds:fd8 + 16 + 15: follows,
# cannot travel) and the first companion slot (ds:1152).
JESSICA = {0x10: 0x02, 0xfd8 + 16 + 15: 0x42, 0x1152: 0x01}


def new_game(engine, out, release):
    """A new game saved into Log 2 from the globe."""
    save_row = '160 187' if release == 'cd' else '160 179'
    script = ['wait 2000', 'click left 160 163', 'wait 2000', 'click left 35 176', 'wait 3000',
              'click left ' + save_row, 'wait 2000', 'click left 160 171', 'wait 2000', 'quit']
    harness.run(engine, out, release, script, SKIP_INTRO)
    return out / 'saves' / ('DUNE37S2.SAV' if release == 'cd' else 'DUNE21S2.SAV')


def patched(save, folder, release, edits):
    packed = save.read_bytes()
    body = bytearray(dune_save_patch.unpack(packed))
    base = len(body) - (4705 if release == 'cd' else 4718)
    for address, value in edits.items():
        body[base + address] = value
    folder.mkdir(parents=True, exist_ok=True)
    (folder / save.name.replace('2.SAV', '1.SAV')).write_bytes(dune_save_patch.pack(body, packed))
    return folder


def load(release):
    row = '160 179' if release == 'cd' else '160 187'
    return ['wait 2000', 'click left 160 163', 'wait 2000', 'click left 35 176', 'wait 3000',
            'click left ' + row, 'wait 2500', 'click left 160 163', 'wait 2000', 'click left 160 163',
            'wait 2500', 'click left 160 163', 'wait 2500']


def followers(engine, out, release):
    """The two cases of a follower who cannot travel; returns the problems."""
    save = new_game(engine, out / 'new', release)
    if not save.is_file():
        return ['no new-game save']
    config = SKIP_INTRO + ['dune_real_time=true']
    problems = []
    walk = []
    for _ in range(5):
        walk += ['click left ' + DOWN, 'wait 1200']
    saves = patched(save, out / 'worm-save', release, JESSICA | {0x2a: 0x4f})
    log, _ = harness.run(engine, out / 'worm', release,
                         load(release) + walk + ['click left ' + ROW2, 'wait 3000', 'click left 95 60',
                                                 'wait 15000', 'quit'], config, saves=saves)
    missing = in_order(log, ['Desert: Paul walks out of place 0', 'Travel: riding a worm to -2', "I'm staying here",
                             'Characters: character 1 stays in the desert', 'Desert: Paul lands'])
    if missing:
        problems.append('worm from the desert: missing, or out of order: "%s"' % missing)
    # Paul in room 3 of the four-room sietch 15 (ds:4..9, 0b, 114e), phase 0x30.
    record = 0x100 + 15 * 0x1c
    sietch = {4: 3, 5: 8, 6: 0x80, 7: 16, 8: 8, 9: 16, 0x0b: 3, 0x2a: 0x30, 0x114e: record & 0xff,
              0x114f: record >> 8}
    saves = patched(save, out / 'sietch-save', release, JESSICA | sietch)
    log, _ = harness.run(engine, out / 'sietch', release,
                         load(release) + ['click left ' + DOWN, 'wait 3000', 'quit'],
                         config + ['dune_room_scans=1'], saves=saves)
    if 'Room 3 of place 15' not in log:
        problems.append('the patched save did not load into the sietch')
    elif 'Room: the move is interrupted' in log or 'Room 1 of place 15' not in log:
        problems.append('Jessica holds Paul in the sietch')
    return problems


def in_order(log, texts):
    at = 0
    for text in texts:
        found = log.find(text, at)
        if found < 0:
            return text
        at = found + len(text)
    return None


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    failed = False
    for release in ('floppy', 'cd'):
        problems = followers(sys.argv[1], Path(sys.argv[2]).resolve() / release, release)
        failed |= bool(problems)
        print('%s a follower who cannot travel, %s: %s' % ('FAIL' if problems else 'PASS', release,
              '; '.join(problems) or 'left in the desert at a worm call, does not hold Paul in a sietch'))
    saves = harness.captures() / 'chapters/ch02/saves'
    if not saves.is_dir():
        print('SKIP room line again: no chapter-2 save of the original (%s)' % saves)
        if failed:
            raise SystemExit(1)
        return
    log, _ = harness.run(sys.argv[1], Path(sys.argv[2]) / 'again', 'floppy', route(),
                         ['dune_real_time=true', 'dune_room_rotations=54,117,30', 'dune_room_scans=1',
                          'dune_scene_scripts=1'], saves=saves)
    count = log.count('Dialogue: entry 728,')
    if count != 2:
        raise SystemExit('FAIL room line again: entry 728 played %d time(s), expected 2' % count)
    print('PASS room line again: entry 728 played on both visits to the equipment room')
    if failed:
        raise SystemExit(1)


main()
