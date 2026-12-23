#!/usr/bin/env python3
"""Check retained chapter-17 vision ordering; this is not full parity."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ordered(text, markers):
    pos = 0
    for marker in markers:
        pos = text.find(marker, pos)
        if pos < 0:
            raise SystemExit('FAIL: missing or out-of-order marker: ' + marker)
        pos += len(marker)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'engine', 'out'):
        ap.add_argument('--' + name, type=Path, required=True)
    a = ap.parse_args()
    original, engine = (p.resolve(strict=True) for p in (a.original, a.engine))
    seed = '79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030'
    native_meta = json.loads((original / 'provenance.json').read_text())
    engine_meta = json.loads((engine / 'result.json').read_text())
    if native_meta.get('returnCode') != 0 or native_meta.get('seedSha256') != seed or engine_meta.get('exit') != 0:
        raise SystemExit('FAIL: missing successful run or matching recorded seed')
    native_script = original / 'input.script'
    native_log = original / 'frames/autoplay.log'
    native_frame = original / 'frames/c17-17.png'
    engine_script = engine / 'input.script'
    engine_log = engine / 'saves/dune-ios.log'
    engine_frame = engine / 'frames/c17-17.png'
    binary = engine / 'scummvm'
    expected = {native_script: 'ab92d9306c1ee7f3c6264318c5b14861332adeae626bfb830cc0ca643e387c54',
                native_log: '45dd133ef8b9084a8117b4aae157af795795960db42c4ae84bc7a1995b99f8b1',
                native_frame: 'df12723e816eba6f26a62fcd00055fbde7f5751e1aac3d23e33e35d18efd70c2'}
    for path, digest in expected.items():
        if sha(path) != digest:
            raise SystemExit('FAIL: changed native artifact: ' + str(path))
    for path in (binary, engine_script):
        if engine_meta['inputs_sha256'].get(str(path)) != sha(path):
            raise SystemExit('FAIL: changed engine input: ' + str(path))
    if engine_meta.get('game_log_sha256') != sha(engine_log) or engine_meta.get('c17_17_sha256') != sha(engine_frame):
        raise SystemExit('FAIL: changed engine output')
    inputs = [native_script, native_log, native_frame, original / 'provenance.json', engine_script,
              engine_log, engine_frame, binary, engine / 'result.json']
    hashes = {str(path): sha(path) for path in inputs}
    native = native_log.read_text()
    native_patterns = [r'\[\s*106110 ms\] EDGE-SEND button=Left down=True',
                       r'\[\s*106200 ms\] EDGE-SEND button=Left down=False',
                       r'\[\s*106264 ms\] TRANSITION-CALL ip=3090 ax=1014',
                       r'\[\s*106806 ms\] TRANSITION-CALL ip=2E26 ax=0028',
                       r'\[\s*107533 ms\] VISION-TIMER ip=D284.*ax=0004',
                       r'\[\s*109580 ms\] checkpoint c17-17']
    native_positions = [re.search(pattern, native) for pattern in native_patterns]
    if any(m is None for m in native_positions) or [m.start() for m in native_positions] != sorted(m.start() for m in native_positions):
        raise SystemExit('FAIL: original transition observations missing or reordered')
    log = engine_log.read_text()
    segment = log[log.find('checkpoint c17-16'):]
    if not segment.startswith('checkpoint c17-16'):
        raise SystemExit('FAIL: engine did not reach checkpoint 16')
    ordered(segment, ['button-down left 160 80', 'Panel: floppy fold begins', 'button-up left 160 80',
                      'Panel: floppy fold ends', 'Vision: floppy fine glance begins',
                      'Panel: deferred mouse release delivered', 'checkpoint c17-17',
                      'Vision: message 0x4 (dream)', 'condition 684'])
    before_checkpoint = segment[:segment.index('checkpoint c17-17')]
    if 'Vision: message 0x4 (dream)' in before_checkpoint or 'condition 684' in before_checkpoint:
        raise SystemExit('FAIL: engine presented the vision before checkpoint 17')
    if hashes != {str(path): sha(path) for path in inputs}:
        raise SystemExit('FAIL: evidence changed during verification')
    result = {'input_sha256': hashes, 'seed_sha256': seed,
              'engine_checkpoint17_before_condition684': True,
              'native_panel_and_glance_observed_before_release_poll': True,
              'limits': 'Native and engine scripts use different input models and are not matched at every input; '
                        'screenshots, timer phase, full save, later action and whole-scene parity are not asserted. '
                        'Engine binary uses reused build objects; original source is not attested by runner metadata.'}
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print('PASS: retained native transition and current engine checkpoint-17 ordering; evidence:', out)
    print('LIMITS:', result['limits'])


if __name__ == '__main__':
    main()
