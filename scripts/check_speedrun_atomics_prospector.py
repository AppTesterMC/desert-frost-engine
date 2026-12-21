#!/usr/bin/env python3
"""Exercise queued prospector return orders from a staged engine snapshot.

This is a bot regression, not evidence that the original permits atomics on
the prospector. Probe construction is in build_speedrun_atomics_replay.py.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

from check_speedrun_atomics_reservation import SNAPSHOT, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('probe', 'snapshot', 'data', 'out'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    probe, snapshot, data = (p.resolve(strict=True) for p in (a.probe, a.snapshot, a.data))
    if sha(snapshot) != SNAPSHOT:
        ap.error('engine checkpoint does not match the recorded stage-4 state')
    manifest = json.loads((probe / 'provenance.json').read_text())
    if sha(probe / 'scummvm') != manifest['probe_sha256']:
        ap.error('probe differs from its manifest')
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for name, target in (('empty', None), ('queue', 10), ('safe', 4)):
        case = 'prospector-' + name
        run = out / case
        run.mkdir()
        (run / 'saves').mkdir()
        cfg = run / 'config.ini'
        cfg.write_text('[scummvm]\ndune_speedrun=full\ndune_no_music=1\nsavepath=' + str(run / 'saves') +
                       '\ndune_intro_start=99\ndune_floppy_start=99\ndune_rng_seed=1\n')
        env = os.environ.copy()
        env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software',
                   DUNE_ATOMICS_REPLAY=str(snapshot), DUNE_ATOMICS_AFTER=str(run / 'after.bin'), DUNE_ATOMICS_CASE=case)
        with (run / 'runner.log').open('w') as log:
            subprocess.run([str(probe / 'scummvm'), '-c', str(cfg), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=' + str(data), 'dune'], cwd=run, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=60, check=True)
        state = (run / 'after.bin').read_bytes()
        if len(state) != 0x1500:
            raise SystemExit('FAIL ' + case + ': state missing or truncated')
        record = 0x8aa + 2 * 27
        occ = state[record + 3]
        offset = int.from_bytes(state[record + 4:record + 6], 'little')
        place = (offset - 0x100) // 28
        queue = [int.from_bytes(state[0x11e0 + i * 2:0x11e2 + i * 2], 'little') for i in range(3)]
        expected_queue = [0 if target is None else 0x100 + 28 * target, 0, 0]
        log = (run / 'saves/dune-ios.log').read_text()
        success = 'troop 3 has the atomics and marches back to place '
        failure = 'troop 3 cannot return with atomics; will retry'
        if queue != expected_queue or not state[record + 25] & 4:
            raise SystemExit(f'FAIL {case}: queue or staged equipment changed: {queue}')
        if name == 'safe':
            if not occ & 0x40 or place != 4 or success + '4' not in log or failure in log:
                raise SystemExit(f'FAIL {case}: actual place={place}, occupation={occ:#x}')
        elif occ & 0x40 or place != 5 or failure not in log or success in log:
            raise SystemExit(f'FAIL {case}: unsafe or falsely logged return, place={place}, occupation={occ:#x}')
        print(f'PASS staged {case}: destination={place}, queue={queue}')


if __name__ == '__main__':
    main()
