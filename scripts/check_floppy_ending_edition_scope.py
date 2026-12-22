#!/usr/bin/env python3
"""Check synthetic CD ending red/green controls; not original-CD parity evidence."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def check(probe, run, data_hash, expected, before, after):
    meta = json.loads((probe / 'provenance.json').read_text())
    pre = json.loads((run / 'prelaunch.json').read_text())
    result = json.loads((run / 'result.json').read_text())
    assert meta['synthetic_scene'] == sha(probe / 'scene.cpp')
    assert meta['synthetic_object'] == sha(probe / 'scene.o')
    assert meta['synthetic_binary'] == sha(probe / 'scummvm') == pre['binary'] == result['binary_after']
    assert pre['config'] == sha(run / 'config-before.ini') and pre['script'] == sha(run / 'input.script')
    assert pre['dat_sha256'] == data_hash == result['dat_sha256_after']
    assert result.get('exit_code') == 0
    assert 'Running Dune (CD/DOS/English)' in (run / 'runner.log').read_text()
    source = (probe / 'scene.cpp').read_text()
    assert ('&& !_ending;' if not expected else '&& !floppyEndingMenu();') in source
    log = (run / 'saves/dune-ios.log').read_text(encoding='latin-1')
    items = ['Dune startup: version=CD', 'Story: the ending', f'Edition probe: load menu preserved {expected}',
             'periods 1', 'Harness: 1 periods pass', f'Edition probe: before time {before}',
             f'Edition probe: after time {after}', 'checkpoint end']
    offset = -1
    for item in items:
        offset = log.find(item, offset + 1)
        assert offset >= 0, (run, item)
    return meta, pre


def check_hover(probe, run, data_hash, should_redraw):
    meta = json.loads((probe / 'provenance.json').read_text())
    pre = json.loads((run / 'prelaunch.json').read_text())
    result = json.loads((run / 'result.json').read_text())
    assert meta['synthetic_scene'] == sha(probe / 'scene.cpp')
    assert meta['synthetic_object'] == sha(probe / 'scene.o')
    assert meta['synthetic_binary'] == sha(probe / 'scummvm') == pre['binary'] == result['binary_after']
    assert pre['config'] == sha(run / 'config-before.ini') and pre['script'] == sha(run / 'input.script')
    assert pre['dat_sha256'] == data_hash == result['dat_sha256_after'] and result.get('exit_code') == 0
    assert 'Running Dune (CD/DOS/English)' in (run / 'runner.log').read_text()
    log = (run / 'saves/dune-ios.log').read_text(encoding='latin-1')
    items = ['Dune startup: version=CD', 'Command selected: DUKE LETO ATREIDES', 'Story: the ending',
             'checkpoint before-hover', 'move 160 163', 'checkpoint after-hover']
    offset = -1
    for item in items:
        offset = log.find(item, offset + 1)
        assert offset >= 0, (run, item)
    between = log.split('move 160 163', 1)[1].split('checkpoint after-hover', 1)[0]
    assert ('Edition hover probe: drawTalk during ending' in between) == should_redraw
    with Image.open(run / 'frames/before-hover.png') as im:
        before = im.convert('RGB')
    with Image.open(run / 'frames/after-hover.png') as im:
        after = im.convert('RGB')
    assert (ImageChops.difference(before, after).getbbox() is not None) == should_redraw
    return meta, pre


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('red-probe', 'green-probe', 'red-run', 'green-run', 'hover-red-probe', 'hover-green-probe',
                'hover-red-run', 'hover-green-run', 'data', 'source'):
        ap.add_argument('--' + arg, type=Path, required=True)
    a = ap.parse_args()
    data_hash = sha(a.data)
    red, rp = check(a.red_probe, a.red_run, data_hash, 0, 2, 2)
    green, gp = check(a.green_probe, a.green_run, data_hash, 1, 2, 3)
    assert rp['script'] == gp['script'] and rp['dat_sha256'] == gp['dat_sha256']
    assert green['staged_scene'] == sha(a.source / 'scene.cpp')
    assert green['staged_story'] == sha(a.source / 'story_scene.cpp')
    assert red['staged_scene'] != green['staged_scene'] and red['staged_story'] != green['staged_story']
    hover_red, hr = check_hover(a.hover_red_probe, a.hover_red_run, data_hash, False)
    hover_green, hg = check_hover(a.hover_green_probe, a.hover_green_run, data_hash, True)
    assert hr['script'] == hg['script'] and hr['dat_sha256'] == hg['dat_sha256']
    assert hover_green['staged_scene'] == sha(a.source / 'scene.cpp')
    assert hover_green['staged_story'] == sha(a.source / 'story_scene.cpp')
    assert hover_red['staged_scene'] != hover_green['staged_scene']
    print('PASS synthetic CD ending red/green: LOAD menu retained and harness period advances 2 to 3')
    print('PASS synthetic CD hover red/green: pre-existing talk redraw path restored')
    print('LIMITS synthetic end state; no original-CD, other edition or natural credits parity claim')


if __name__ == '__main__':
    main()
