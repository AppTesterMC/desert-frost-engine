#!/usr/bin/env python3
"""The shipment journey on both DOS releases (floppy 2878-29a6, CD 2566-26a3).

dune_story_setup=shipment agrees 100 (x 10 kg) with Duncan; Paul leaves the
COMM room and comes back. The journey must run: the receiver (20 and 13
frames), the projection, the star pan, thirty poses of the ship, the way back
and the five folding frames, with the release's three sounds.

Usage: check_dos_shipment_journey.py ENGINE OUTPUT_DIR
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

SOUNDS = {'floppy': ['SD9.HSQ', 'SD9.HSQ', 'SDA.HSQ', 'SD1.HSQ', 'SDA.HSQ', 'SD9.HSQ'],
          'cd': ['SNA.HSQ', 'SN1.HSQ', 'SNA.HSQ', 'SN9.VOC']}
PICTURES = ('receiver', 'projection', 'stars', 'departure', 'folding')


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    script = ['wait 3000', 'click left 275 189', 'wait 3000', 'click left 275 164', 'wait 16000',
              'checkpoint arrived', 'quit']
    failed = False
    for release in ('floppy', 'cd'):
        log, frames = harness.run(sys.argv[1], Path(sys.argv[2]) / release, release, script,
                                  ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1',
                                   'dune_story_setup=shipment', 'dune_real_time=true'])
        sounds = [line.rsplit(' ', 1)[1] for line in log.splitlines() if line.startswith('Shipment: sound ')]
        problems = []
        if sounds != SOUNDS[release]:
            problems.append('sounds %s, expected %s' % (sounds, SOUNDS[release]))
        for text in ('Shipment: receiver, 20 frames', 'Shipment: departure, 30 poses', 'Shipment: the receiver folded'):
            if text not in log:
                problems.append('no "%s"' % text)
        problems += ['no picture shipment-%s' % n for n in PICTURES if not (frames / ('shipment-%s.png' % n)).exists()]
        failed |= bool(problems)
        print('%s shipment journey %s: %s' % ('FAIL' if problems else 'PASS', release,
              '; '.join(problems) or 'receiver, projection, stars, 30 poses, return; sounds ' + ' '.join(sounds)))
    if failed:
        raise SystemExit(1)


main()
