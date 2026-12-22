#!/usr/bin/env python3
"""Check isolated staged ending-menu artifacts; not a natural campaign or pixel-parity test."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops

SEED = 'a9ab13c7dcab8e97de9e461cbe8e62917bd34c8eef4565ac7f4498559da47d76'
NATIVE_EXE = '021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7'
NATIVE_SCRIPT = '707938c4509ee962fdd997d723da6e1afb2b15f7556efb5a3ac4e9b793e5b165'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image(path):
    with Image.open(path) as im:
        return im.convert('RGB')


def ordered(text, *pieces):
    at = -1
    for piece in pieces:
        at = text.find(piece, at + 1)
        if at < 0:
            raise AssertionError('missing or out-of-order: ' + piece)


def verify_run(run, binary):
    info = json.loads((run / 'prelaunch.json').read_text())
    result = json.loads((run / 'result.json').read_text())
    assert info['binary'] == sha(binary) == result['binary_after'], (run, 'binary mismatch')
    assert info['seed'] == SEED == sha(run / 'saves/DUNE21S1.SAV'), (run, 'seed mismatch')
    assert info['script'] == sha(run / 'input.script'), (run, 'script mismatch')
    # ScummVM rewrites config.ini on exit; retain and check its actual
    # prelaunch bytes rather than comparing against the rewritten file.
    assert info['config'] == sha(run / 'config-before.ini'), (run, 'config mismatch')
    assert result.get('exit_code') == 0, (run, result)
    log = (run / 'saves/dune-ios.log').read_text(encoding='latin-1')
    ordered(log, 'periods 1', 'the demand went unanswered', 'Story: the ending', 'checkpoint ending')
    tail = log.split('Story: the ending', 1)[1]
    assert 'Room 8 of place 0' not in tail.split('checkpoint ending', 1)[0], (run, 'room overwrote ending')
    return log


def same_view(a, b):
    return ImageChops.difference(image(a).crop((0, 0, 320, 152)), image(b).crop((0, 0, 320, 152))).getbbox() is None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('suite', 'returns', 'probe-suite', 'binary', 'probe-binary', 'native', 'native-idle', 'native-host'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    native = a.native
    assert sha(native / 'input.script') == NATIVE_SCRIPT
    assert sha(native / 'drive/DUNEPRG.EXE') == NATIVE_EXE
    assert sha(native / 'drive/DUNE21S1.SAV') == SEED
    nlog = (native / 'frames/autoplay.log').read_text()
    ordered(nlog, 'click Left 91 162', 'checkpoint x91', 'click Left 228 162', 'checkpoint x228')
    assert same_view(native / 'frames/staged-after-expiry.png', native / 'frames/x91.png')
    ds = (native / 'frames/x228.ds.bin').read_bytes()
    assert len(ds) == 65536 and int.from_bytes(ds[2:4], 'little') == 2, 'native x228 did not restart'
    native_idle = a.native_idle
    native_meta = json.loads((native_idle / 'prelaunch.json').read_text())
    native_result = json.loads((native_idle / 'result.json').read_text())
    assert native_meta['seed'] == SEED == sha(native_idle / 'drive/DUNE21S1.SAV')
    assert native_meta['exe'] == NATIVE_EXE == sha(native_idle / 'drive/DUNEPRG.EXE') == native_result['exe_after']
    assert native_meta['host'] == sha(a.native_host) == native_result['host_after']
    assert native_meta['script'] == sha(native_idle / 'input.script') and native_result['exit_code'] == 0
    na = (native_idle / 'frames/staged-after-expiry.ds.bin').read_bytes()
    nb = (native_idle / 'frames/idle.ds.bin').read_bytes()
    assert len(na) == len(nb) == 65536 and int.from_bytes(na[2:4], 'little') == 0x16c5
    assert int.from_bytes(nb[2:4], 'little') == 0x16c6
    assert ImageChops.difference(image(native_idle / 'frames/staged-after-expiry.png'), image(native_idle / 'frames/idle.png')).getbbox() is None
    logs = {name: verify_run(a.suite / name, a.binary) for name in ('boundary', 'load-cancel', 'load-select', 'exit', 'idle', 'clock', 'resume-restart', 'resume-load', 'french', 'german')}
    boundary = logs['boundary']
    ordered(boundary, 'checkpoint ending', 'click left 160 80', 'checkpoint outside', 'click left 91 162',
            'checkpoint left-edge', 'click left 228 162', 'Ending: RESTART GAME', 'Room 10 of place 0', 'checkpoint restarted')
    assert 'Ending:' not in boundary.split('checkpoint ending', 1)[1].split('click left 228 162', 1)[0]
    frames = a.suite / 'boundary/frames'
    assert same_view(frames / 'ending.png', frames / 'outside.png')
    assert same_view(frames / 'ending.png', frames / 'left-edge.png')
    ordered(logs['load-cancel'], 'click left 120 170', 'Ending: LOAD GAME', 'checkpoint load-list',
            'click left 120 194', 'checkpoint canceled')
    assert same_view(a.suite / 'load-cancel/frames/ending.png', a.suite / 'load-cancel/frames/canceled.png')
    ordered(logs['load-select'], 'Ending: LOAD GAME', 'Ending: load slot 0', 'Room 8 of place 0', 'checkpoint loaded')
    ordered(logs['exit'], 'Ending: EXIT GAME', 'checkpoint confirmation', 'click left 120 170',
            'checkpoint declined', 'Ending: EXIT GAME', 'Ending: exit confirmed')
    assert 'checkpoint after-exit' not in logs['exit']
    returned = verify_run(a.returns / 'menu-returns', a.binary)
    ordered(returned, 'Ending: LOAD GAME', 'click left 120 194', 'Ending: EXIT GAME',
            'click left 120 170', 'Ending: LOAD GAME', 'checkpoint reopened-load')
    idle = logs['idle'].split('checkpoint ending', 1)[1]
    assert 'Ending: clock-only time 0x16c6 (+1)' in idle and 'Clock:' not in idle
    assert ImageChops.difference(image(a.suite / 'idle/frames/ending.png'), image(a.suite / 'idle/frames/idle.png')).getbbox() is None
    clock = logs['clock'].split('checkpoint ending', 1)[1]
    ordered(clock, 'periods 16', 'Ending: clock-only time 0x16d5 (+16)', 'checkpoint clock')
    assert 'Harness: 16 periods pass' not in clock and 'Clock:' not in clock
    ordered(logs['resume-restart'], 'Ending: clock-only time 0x16d5 (+16)', 'Ending: RESTART GAME',
            'periods 1', 'Harness: 1 periods pass', 'checkpoint resumed')
    ordered(logs['resume-load'], 'Ending: clock-only time 0x16d5 (+16)', 'Ending: load slot 0',
            'periods 1', 'Harness: 1 periods pass', 'Story: the ending', 'checkpoint resumed')
    english = image(a.suite / 'boundary/frames/ending.png').crop((88, 3, 288, 64))
    french = image(a.suite / 'french/frames/ending.png').crop((88, 3, 288, 64))
    german = image(a.suite / 'german/frames/ending.png').crop((88, 3, 288, 64))
    assert ImageChops.difference(english, french).getbbox() and ImageChops.difference(french, german).getbbox()
    for name in ('code6-localized', 'code6-empty'):
        verify_run(a.probe_suite / name, a.probe_binary)
    first = image(a.probe_suite / 'code6-localized/frames/ending.png')
    second = image(a.probe_suite / 'code6-empty/frames/ending.png')
    assert ImageChops.difference(first, second).getbbox() is None
    assert ImageChops.difference(first.crop((88, 3, 288, 64)), french).getbbox()
    print('PASS staged floppy menu controls, original/engine 70-second clock-only idle, load/restart and synthetic code-6 locale/empty-text check')
    print('LIMITS synthetic seed/period and code-6 trigger; RNG, timer phase, natural battle, full campaign, pixel parity and untested edges remain unverified')


if __name__ == '__main__':
    main()
