#!/usr/bin/env python3
"""The COMM room on both DOS releases (CD 2f5d, 2806, 28a1-2907, 2999-29c7;
floppy 3204, 2b17, 2bad-2c10, 2c8f-2cc0).

dune_story_setup=comm leaves the Emperor's demand waiting with Paul in the
COMM room. The room must be drawn with the signal picture (PALACE.SAL #6),
the list and the pick must animate the receiver with the release's sounds,
the sender's face must appear at its place, and " Viewed" must mark the
sender, close the console and scan the room with pending action 6.
dune_story_setup=comm-thufir puts Thufir in the room: after " Viewed" he
speaks unprompted (condition 143, ds:23 == 6, the random word's two low
bits clear; the harness sets that word).
The command panel folds with each of the console's menus (CD 2861-289e,
29d4-29eb, 2997-29d1; floppy 2ccb-2cdb, 2c9f-2cdb): in with the list of
senders, out with Cancel, and into the room's rows after " Viewed" unless
somebody speaks up.
dune_story_setup=comm-final leaves only the Emperor's last answer (variant
0x0c): closing it must end the game.

Usage: check_dos_comm_room.py ENGINE OUTPUT_DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

CONFIG = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1', 'dune_real_time=true',
          'dune_room_scans=1', 'dune_scene_scripts=1', 'dune_test_comm_scan_probe=true']
SCRIPT = ['wait 4000', 'checkpoint room', 'click left 160 171', 'wait 3000', 'checkpoint list',
          'click left 160 163', 'wait 3500', 'checkpoint message', 'click left 20 20', 'wait 3500',
          'checkpoint after', 'quit']
# What the log must hold, in this order. None: the release plays no sound there.
ORDER = {
    'floppy': ['PALACE.SAL #6): drawn', 'COMM: incoming signal, 20 frames', 'COMM: sound SD9.HSQ',
               'Panel: floppy fold begins',
               'COMM: connecting, 13 frames', 'COMM: sound SD9.HSQ', 'COMM: sound SDA.HSQ',
               'COMM: sender 11 appears at (157, 12)', 'COMM: viewed, person 11, unread 0, record flags',
               'COMM: sound SDA.HSQ', 'COMM: the receiver folds, 5 frames', 'COMM: sound SD9.HSQ',
               'PALACE.SAL #5): drawn', 'Harness: COMM scan operands', 'Panel: floppy fold begins'],
    'cd': ['PALACE.SAL #6): drawn', 'COMM: incoming signal, 20 frames', 'Panel: CD fold begins',
           'COMM: connecting, 13 frames',
           'COMM: sound SNA.HSQ', 'COMM: sender 11 appears at (157, 12)',
           'COMM: viewed, person 11, unread 0, record flags', 'COMM: sound SNA.HSQ',
           'COMM: the receiver folds, 5 frames', 'COMM: sound SN9.VOC', 'PALACE.SAL #5): drawn',
           'Harness: COMM scan operands', 'Panel: CD fold begins'],
}
# The list of senders opened and put away again with Cancel.
CANCEL = SCRIPT[:5] + ['click left 160 171', 'wait 2500', 'checkpoint cancelled', 'quit']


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
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / release, release, SCRIPT,
                                  CONFIG + ['dune_story_setup=comm'])
        problems = []
        missing = in_order(log, ORDER[release])
        if missing:
            problems.append('missing, or out of order: "%s"' % missing)
        for line in log.splitlines():
            if line.startswith('COMM: viewed') and int(line.rsplit(' ', 1)[1], 16) & 0x24 != 0x20:
                problems.append('the sender is not marked: %s' % line)
            if line.startswith('Harness: COMM scan operands') and 'b23=6' not in line:
                problems.append('scan context: %s' % line)
        if release == 'cd' and 'COMM: connecting' in log:
            part = log[log.find('COMM: incoming signal'):log.find('COMM: sender 11')]
            if 'SD9' in part or 'SN9' in part:
                problems.append('the CD sounds the console while connecting')
        problems += ['no picture %s' % n for n in ('room', 'comm-sender', 'message', 'comm-folding', 'after')
                     if not (frames / (n + '.png')).exists()]
        failed |= bool(problems)
        print('%s COMM room %s: %s' % ('FAIL' if problems else 'PASS', release, '; '.join(problems) or
              'signal picture, 20 and 13 frames, sender 11 at (157, 12), viewed, 5 folding frames, scan 6'))
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / (release + '-cancel'), release, CANCEL,
                                  CONFIG + ['dune_story_setup=comm'])
        fold = 'Panel: %s fold begins' % ('CD' if release == 'cd' else release)
        missing = in_order(log, ['COMM: incoming signal', fold, fold])
        failed |= bool(missing)
        print('%s the panel folds in with the list and out with Cancel, %s%s' % ('FAIL' if missing else 'PASS',
              release, ': one "%s" short' % missing if missing else ''))
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / (release + '-thufir'), release,
                                  SCRIPT, CONFIG + ['dune_story_setup=comm-thufir', 'dune_test_comm_scan_rng=0'])
        entry = 'Dialogue: entry %d,' % (1088 if release == 'floppy' else 1092)
        missing = in_order(log, ['COMM: viewed, person 11', 'Harness: COMM scan operands', entry])
        failed |= bool(missing)
        print('%s Thufir speaks after " Viewed", %s%s' % ('FAIL' if missing else 'PASS', release,
              ': no "%s"' % missing if missing else ' (%s)' % entry.rstrip(',')))
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / (release + '-final'), release,
                                  SCRIPT[:-3] + ['wait 6000', 'checkpoint after', 'quit'],
                                  CONFIG + ['dune_story_setup=comm-final'])
        missing = in_order(log, ['COMM: message from person 11 (variant 12)', 'COMM: viewed, person 11',
                                 'Story: the ending "As Paul Atreides failed'])
        failed |= bool(missing)
        print('%s the last answer ends the game, %s%s' % ('FAIL' if missing else 'PASS', release,
              ': no "%s"' % missing if missing else ''))
    if failed:
        raise SystemExit(1)


main()
