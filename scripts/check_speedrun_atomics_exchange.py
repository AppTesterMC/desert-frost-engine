#!/usr/bin/env python3
"""Check bot atomic reallocation from a captured, blocked floppy campaign.

The probe restores only engine data, skips the council and uses staged variants;
this is bot regression evidence, not original-game or complete-campaign parity.
Build the probe with scripts/build_speedrun_atomics_replay.py.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

SNAPSHOT = 'ea2cdc0c37c902362aa740977f6108ba28ea937174e86618250f771d5af679e1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(state, ident):
    offset = 0x8aa + (ident - 1) * 27
    return state[offset:offset + 27]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('probe', 'snapshot', 'data', 'out'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    probe, snapshot, data = (p.resolve(strict=True) for p in (a.probe, a.snapshot, a.data))
    if sha(snapshot) != SNAPSHOT:
        ap.error('snapshot differs from the retained blocked campaign')
    manifest = json.loads((probe / 'provenance.json').read_text())
    if sha(probe / 'scummvm') != manifest['probe_sha256']:
        ap.error('probe differs from its manifest')
    original = snapshot.read_bytes()
    if len(original) != 0x1500 or not record(original, 27)[25] & 4 or record(original, 48)[25] & 4:
        ap.error('unexpected atomic ownership in checkpoint')
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for case in ('exchange', 'captured-recipient', 'no-improvement'):
        state = bytearray(original)
        if case == 'captured-recipient':
            state[0x8aa + (48 - 1) * 27 + 3] |= 0x20
        if case == 'no-improvement':
            for ident in range(1, 69):
                off = 0x8aa + (ident - 1) * 27
                if not state[off + 25] & 4:
                    state[off + 26] = 1
        run = out / case
        run.mkdir()
        (run / 'saves').mkdir()
        fixture = run / 'state.bin'
        fixture.write_bytes(state)
        cfg = run / 'config.ini'
        cfg.write_text('[scummvm]\ndune_speedrun=full\ndune_no_music=1\nsavepath=' + str(run / 'saves') +
                       '\ndune_intro_start=99\ndune_floppy_start=99\ndune_rng_seed=1\n')
        env = os.environ.copy()
        env.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software',
                   DUNE_ATOMICS_REPLAY=str(fixture), DUNE_ATOMICS_AFTER=str(run / 'after.bin'), DUNE_ATOMICS_CASE='exchange')
        with (run / 'runner.log').open('w') as log:
            subprocess.run([str(probe / 'scummvm'), '-c', str(cfg), '--gfx-mode=surface', '--no-fullscreen',
                            '--path=' + str(data), 'dune'], cwd=run, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=60, check=True)
        after = (run / 'after.bin').read_bytes()
        if len(after) != 0x1500:
            raise SystemExit('FAIL ' + case + ': state missing or truncated')
        log = (run / 'saves/dune-ios.log').read_text()
        transfer = 'atomics transferred at place 2 from troop 27 to larger troop '
        if case == 'exchange':
            if record(after, 27)[25] & 4 or not record(after, 48)[25] & 4 or transfer + '48' not in log:
                raise SystemExit('FAIL exchange: atomics were not moved to the larger eligible troop')
        elif case == 'captured-recipient':
            if record(after, 48)[25] & 4 or record(after, 27)[25] & 4 or not record(after, 53)[25] & 4 or transfer + '53' not in log:
                raise SystemExit('FAIL captured-recipient: captured troop was selected or eligible alternative missed')
        elif not record(after, 27)[25] & 4 or 'atomics transferred' in log:
            raise SystemExit('FAIL no-improvement: atomics transferred without a larger eligible troop')
        # A transfer cannot create equipment or alter the place's stock count.
        if state[0x100 + 2 * 28 + 25] != after[0x100 + 2 * 28 + 25]:
            raise SystemExit('FAIL ' + case + ': location atomic stock changed')
        before_total = sum(bool(record(state, ident)[25] & 4) for ident in range(1, 69))
        after_total = sum(bool(record(after, ident)[25] & 4) for ident in range(1, 69))
        if before_total != after_total:
            raise SystemExit(f'FAIL {case}: atomic ownership count changed {before_total}->{after_total}')
        print('PASS', case)


if __name__ == '__main__':
    main()
