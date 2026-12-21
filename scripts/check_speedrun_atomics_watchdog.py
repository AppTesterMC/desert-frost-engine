#!/usr/bin/env python3
"""Check staged carrier watchdog and paused-fetcher controls.

These are synthetic engine-state probes, not original-game evidence.
"""
import argparse
import json
from pathlib import Path
from check_speedrun_atomics_reservation import SNAPSHOT, atomics, sha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--snapshot', type=Path, required=True)
    ap.add_argument('--cases', type=Path, required=True)
    a = ap.parse_args()
    if sha(a.snapshot) != SNAPSHOT:
        ap.error('engine checkpoint does not match the recorded stage-4 state')
    root = a.cases.resolve(strict=True)

    def case(name):
        path = root / ('case-' + name)
        meta = json.loads((path / 'provenance.json').read_text())
        if sha(path / 'scummvm') != meta['probe_sha256']:
            raise SystemExit('FAIL ' + name + ': binary differs from manifest')
        state = (path / 'after.bin').read_bytes()
        if len(state) != 0x1500:
            raise SystemExit('FAIL ' + name + ': missing state')
        record = 0x8aa + 9 * 27
        offset = int.from_bytes(state[record + 4:record + 6], 'little')
        return {'state': state, 'place': (offset - 0x100) // 28, 'occ': state[record + 3],
                'speech': int.from_bytes(state[record + 18:record + 20], 'little'),
                'coords': state[record + 6:record + 10], 'eq': state[record + 25],
                'log': (path / 'saves/dune-ios.log').read_text()}

    for name in ('return-moving-hostile', 'return-moving-stall', 'return-moving-paused-hostile',
                 'return-initial-moving', 'return-initial-captured'):
        c = case(name)
        if c['place'] not in (2, 4) or not c['occ'] & 0x40 or not c['eq'] & 4:
            raise SystemExit(f'FAIL {name}: destination={c["place"]} occ={c["occ"]:#x}')
        if f'troop 10 ordered to redirect its atomics toward place {c["place"]}' not in c['log']:
            raise SystemExit('FAIL ' + name + ': accepted redirect was not logged')
    c = case('return-only-safe')
    if (c['place'] != 3 or not c['occ'] & 0x40 or
            'troop 10 cannot return with atomics; will retry' not in c['log'] or
            'troop 10 ordered to redirect its atomics' in c['log']):
        raise SystemExit('FAIL return-only-safe: current order not retained accurately')
    paused, recovered = case('return-moving-paused'), case('return-moving-paused-recover')
    if (paused['place'] != 3 or not paused['occ'] & 0x40 or not paused['speech'] & 0x400 or
            'troop 10 ordered to redirect its atomics' in paused['log']):
        raise SystemExit('FAIL return-moving-paused: legitimate pause was redirected')
    if (recovered['speech'] & 0x400 or recovered['coords'] == paused['coords'] or
            recovered['place'] != 3 or recovered['occ'] & 0x40):
        raise SystemExit('FAIL return-moving-paused-recover: travel did not resume and arrive')

    fetch_pause, fetch_recover = case('fetch-paused'), case('fetch-paused-recover')
    release = 'troop 10 cannot complete its atomics reservation at place 3'
    if (not fetch_pause['occ'] & 0x40 or not fetch_pause['speech'] & 0x400 or
            release in fetch_pause['log'] or atomics(fetch_pause['state'], 3)[0] < 1):
        raise SystemExit('FAIL fetch-paused: reservation not retained during legitimate pause')
    if (release in fetch_recover['log'] or fetch_recover['speech'] & 0x400 or
            10 not in atomics(fetch_recover['state'], 3)[1]):
        raise SystemExit('FAIL fetch-paused-recover: paused reservation did not reach pickup')
    stall, recovery = case('sole-fetch-stall'), case('sole-fetch-recover')
    if release not in stall['log'] or not stall['occ'] & 0x40 or stall['place'] != 3:
        raise SystemExit('FAIL sole-fetch-stall: expected reservation release while still moving')
    if release not in recovery['log'] or 10 not in atomics(recovery['state'], 3)[1]:
        raise SystemExit('FAIL sole-fetch-recover: movement did not resume to pickup')
    print('PASS staged moving-carrier redirects, safe-only limit, pause/recovery and sole-fetcher controls')


if __name__ == '__main__':
    main()
