#!/usr/bin/env python3
"""Compare a read-only COMM scan probe with uninstrumented harness runs.

Both runs use the same fixed initial engine seed; neither forces the scan word.
The original saved games must be supplied locally and are not distributed here.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'double': 'b3d79d4120fe4c3f88e21d1f75706ddb5dafcd1dcb0e06215e794757ca259585',
    'half': '7b8aaeccd8a6412543f5bf56ec107172532dbed9af4a7518147ecda35f84ed42',
}
PROBE = re.compile(r'Harness: COMM scan operands w00=([0-9a-f]{4}) b23=(\d+) be9=(\d+) bdb=(\d+)')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_one(root, binary, data, script, label, seed, probe):
    case = root / (label + ('-probe' if probe else '-baseline'))
    (case / 'saves').mkdir(parents=True)
    (case / 'frames').mkdir()
    shutil.copyfile(seed, case / 'saves/DUNE21S1.SAV')
    options = {'savepath': case / 'saves', 'dune_input': script,
               'dune_checkpoint_dir': case / 'frames', 'dune_floppy_start': '99',
               'dune_intro_start': '99', 'dune_no_music': '1', 'dune_language': '1',
               'dune_rng_seed': '1', 'dune_real_time': 'true', 'dune_room_scans': '1',
               'dune_scene_scripts': '1'}
    if probe:
        options['dune_test_comm_scan_probe'] = 'true'
    config = case / 'game.ini'
    config.write_text('[scummvm]\n' + ''.join(f'{k}={v}\n' for k, v in options.items()))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    with (case / 'stdout.log').open('w') as stream:
        result = subprocess.run([str(binary), '-c', str(config), '--gfx-mode=surface', '--no-fullscreen',
                                 '--path=' + str(data), 'dune'], cwd=case, env=env,
                                stdout=stream, stderr=subprocess.STDOUT, timeout=120)
    logpath = case / 'saves/dune-ios.log'
    log = logpath.read_text() if logpath.is_file() else ''
    reply = 426 if label == 'double' else 427
    if result.returncode or f'condition {reply},' not in log or 'checkpoint closed' not in log:
        raise RuntimeError(f'{case}: expected reply or checkpoint missing (exit {result.returncode})')
    if 'Harness: COMM scan random word' in log or 'dune_test_comm_scan_rng' in config.read_text():
        raise RuntimeError(f'{case}: forced scan word was unexpectedly enabled')
    matches = PROBE.findall(log)
    if len(matches) != int(probe):
        raise RuntimeError(f'{case}: expected {int(probe)} probe lines, got {len(matches)}')
    after_reply = log.split('Talk command:  Viewed', 1)
    if len(after_reply) != 2:
        raise RuntimeError(f'{case}: message close missing')
    section = after_reply[1].split('checkpoint closed', 1)[0]
    transcript = [line for line in section.splitlines() if line.startswith(
        ('Conversation:', 'Room: character', 'Dialogue:', 'Talk command:'))]
    result_info = {'scenario': label, 'probe': probe, 'seed_sha256': sha(seed),
                   'selected_143': any('condition 143,' in line for line in transcript),
                   'transcript': transcript, 'log_sha256': sha(logpath),
                   'closed_frame_sha256': sha(case / 'frames/closed.png')}
    if probe:
        word, context, sender, flag = matches[0]
        result_info['operands'] = {'w00': word, 'b23': int(context), 'be9': int(sender), 'bdb': int(flag)}
    return result_info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--double-save', type=Path, required=True)
    parser.add_argument('--half-save', type=Path, required=True)
    parser.add_argument('--out-root', type=Path, required=True)
    args = parser.parse_args()
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seeds = {'double': args.double_save.resolve(strict=True), 'half': args.half_save.resolve(strict=True)}
    for label, seed in seeds.items():
        if sha(seed) != EXPECTED[label]:
            parser.error(f'{label} save does not match the retained original input')
    args.out_root.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='comm-scan-probe-', dir=args.out_root)).resolve()
    binary = root / 'scummvm'
    before = sha(engine)
    shutil.copy2(engine, binary)
    if sha(binary) != before or sha(engine) != before:
        raise RuntimeError('engine changed during copy')
    script = root / 'input.script'
    shutil.copyfile(ROOT / 'tests/regression/floppy-comm-overpayment-reply.script', script)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(run_one, root, binary, data, script, label, seed, probe)
                   for label, seed in seeds.items() for probe in (False, True)]
        rows = [future.result() for future in futures]
    for label in seeds:
        base, observed = [row for row in rows if row['scenario'] == label]
        if base['transcript'] != observed['transcript']:
            raise RuntimeError(f'{label}: probe changed the observed post-COMM transcript; evidence: {root}')
        if base['closed_frame_sha256'] != observed['closed_frame_sha256']:
            raise RuntimeError(f'{label}: probe changed the closed checkpoint image; evidence: {root}')
    report = {'engine_sha256': before, 'script_sha256': sha(script), 'cases': rows,
              'scope': 'Read-only engine probe comparison from two saved states, with fixed initial seed 1. '
                       'Native hidden seed and input timing are not matched; logging can affect wall-clock scheduling. '
                       'Matching transcripts and checkpoint images does not establish full state parity.'}
    (root / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'evidence': str(root), 'cases': rows, 'scope': report['scope']}, indent=2))


if __name__ == '__main__':
    main()
