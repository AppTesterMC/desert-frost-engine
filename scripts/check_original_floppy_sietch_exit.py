#!/usr/bin/env python3
"""Compare the floppy sietch exit with the original on the same player save.

In Carthag-Tuek's first cave, save Log 1 through the globe. Supply that
unmodified save and the Spice86 autoplay.sh for the original floppy release.
The output retains both input scripts, captures and the measured results.
"""
import argparse
from bisect import bisect_right
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np
from PIL import Image

# SEG VGA:2e5e. One position in every 4x4 square per retrace.
ORDER = [(1, 1), (0, 3), (3, 2), (2, 0), (0, 1), (2, 3), (0, 0), (1, 2),
         (3, 0), (1, 3), (2, 1), (3, 3), (2, 2), (1, 0), (3, 1), (0, 2)]
# Allow the desktop harness to finish PNG compression between samples.
TIMES = tuple(range(64, 625, 14))
LIVE_TIMES = TIMES[3::7]
LOAD = """wait 500
click left 160 163
wait 3000
click left 35 176
wait 3000
click left 160 187
wait 2000
click left 160 163
wait 5000
click left 160 163
wait 3000
click left 160 163
wait 3000
move 275 189
wait 50
checkpoint before-exit
"""


def write_input(path, native):
    # The Spice86 mouse moves first and sends button-down 30 ms later.
    events = [(0 if native else 30, 'click left 275 189')]
    events.extend((ms, f'checkpoint exit-{ms:03}') for ms in (TIMES if native else LIVE_TIMES))
    lines = [LOAD.rstrip()]
    previous = 0
    for ms, command in sorted(events):
        if ms > previous:
            lines.append(f'wait {ms - previous}')
        lines.append(command)
        previous = ms
    path.write_text('\n'.join(lines + ['wait 200', 'checkpoint after-exit', 'quit', '']))


def recorded_frames(directory):
    frames = sorted(directory.glob('*.bmp'))
    starts = [i for i, path in enumerate(frames) if path.name.endswith('-d00055.bmp')]
    if len(starts) != 1:
        raise ValueError('Missing or ambiguous pressed-control frame in the sietch exit recording')
    frames = frames[starts[0]:starts[0] + 33]
    durations = [int(p.stem.split('-d')[1]) for p in frames]
    expected = [55] + [(n + 1) * 1000 // 70 - n * 1000 // 70 for n in range(32)]
    if durations != expected:
        raise ValueError(f'Expected both 16-step VGA passes, got recorded durations {durations}')
    # Button-down is 30 ms after the mouse move on both hosts.
    ends = np.cumsum(durations) + 30
    return [frames[min(bisect_right(ends, ms), 32)] for ms in TIMES]


def levels(folder, frames):
    def lit(path):
        with Image.open(path) as im:
            assert im.size == (320, 200)
            return np.asarray(im.convert('RGB')).max(axis=2) > 8

    old, new = (lit(folder / (name + '.png')) for name in ('before-exit', 'after-exit'))
    # Only pixels lit in both endpoint images can distinguish a cleared
    # position. This also tolerates different natural NPC landing positions.
    mask = (old & new)[:152]
    masks = [mask[y::4, x::4] for x, y in ORDER]
    hud = min(old[152:].sum(), new[152:].sum())
    samples = []
    for frame in frames:
        image = lit(frame)
        if image[152:].sum() < hud / 2:
            raise ValueError(f'{frame}: command panel disappeared')
        samples.append([image[y:152:4, x::4][valid].mean() for (x, y), valid in zip(ORDER, masks)])
    return np.array(samples)


def check_curve(samples, folder):
    lit_tiles = samples.sum(axis=1)
    black = int(np.argmin(lit_tiles))
    if lit_tiles[black] > 0.1:
        raise ValueError(f'{folder}: no blackout between the two passes')
    for pass_frames in [samples[:black + 1], 1 - samples[black:]]:
        if np.any(np.diff(pass_frames.sum(axis=1)) > 0.1):
            raise ValueError(f'{folder}: dissolve reversed before the palette change')
        if np.any(np.diff(pass_frames, axis=1) < -0.02):
            raise ValueError(f'{folder}: grid positions changed in the wrong order')
        # A true VGA sweep changes at most one position at a time.
        if np.any(((pass_frames > 0.02) & (pass_frames < 0.98)).sum(axis=1) > 1):
            raise ValueError(f'{folder}: multiple partial grid positions in one sweep')
        if len(set(np.rint(pass_frames.sum(axis=1)))) < 14:
            raise ValueError(f'{folder}: fewer than 14 of 16 retrace intervals were observed')
    return lit_tiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('binary', 'floppy_data', 'sietch_save', 'dos_autoplay', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for name in ('saves', 'original-saves', 'original', 'engine', 'recording'):
        (work / name).mkdir()
    for name in ('saves', 'original-saves'):
        shutil.copyfile(args.sietch_save, work / name / 'DUNE21S1.SAV')
    write_input(work / 'original.script', True)
    write_input(work / 'engine.script', False)
    subprocess.run([args.dos_autoplay.resolve(), work / 'original.script', work / 'original'],
                   env=dict(os.environ, DUNE_DOS_GAME=str(args.floppy_data.resolve()), AUTOPLAY_EXE='DUNEPRG.EXE',
                            AUTOPLAY_SAVES_IN=str(work / 'original-saves')), check=True, timeout=250)
    ini = work / 'game.ini'
    ini.write_text('[scummvm]\ngfx_mode=surfacesdl\ndune_floppy_start=99\ndune_no_music=1\ndune_real_time=true\n'
                   f'dune_record={work}/recording\nsavepath={work}/saves\ndune_checkpoint_dir={work}/engine\ndune_input={work}/engine.script\n')
    subprocess.run([args.binary.resolve(), '-c', ini, '--no-fullscreen',
                    '--path=' + str(args.floppy_data.resolve()), 'dune'], check=True, timeout=100,
                   env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software'))
    log = (work / 'saves/dune-ios.log').read_text()
    before, during = log.split('checkpoint before-exit', 1)
    if 'Room 2 of place 12' not in before or 'Room 1 of place 12' not in during:
        raise ValueError('Expected to load Carthag-Tuek room 2 and walk outside (room 1).')
    original, engine = work / 'original', work / 'engine'
    dos = check_curve(levels(original, [original / f'exit-{t:03}.png' for t in TIMES]), original)
    movie = check_curve(levels(engine, recorded_frames(work / 'recording')), engine)
    # Independent screen samples use a slower cadence, so writing PNG output
    # cannot monopolise the input loop while the transition is playing.
    live = levels(engine, [engine / f'exit-{t:03}.png' for t in LIVE_TIMES]).sum(axis=1)
    live_error = float(np.abs(dos[3::7] - live).max())
    error = float(np.abs(dos - movie).max())
    report = {'binary_sha256': hashlib.sha256(args.binary.read_bytes()).hexdigest(),
              'native_save_sha256': hashlib.sha256(args.sietch_save.read_bytes()).hexdigest(),
              'dos_program_sha256': hashlib.sha256((args.floppy_data / 'DUNEPRG.EXE').read_bytes()).hexdigest(),
              'max_recording_difference_in_70_hz_sweeps': error,
              'max_live_difference_in_70_hz_sweeps': live_error,
              'live': [{'ms': t, 'lit_of_16': round(float(e), 3)} for t, e in zip(LIVE_TIMES, live)],
              'samples': [{'ms': t, 'original_lit_of_16': round(float(o), 3),
                           'recorded_lit_of_16': round(float(e), 3)} for t, o, e in zip(TIMES, dos, movie)]}
    (work / 'sietch-exit.json').write_text(json.dumps(report, indent=2) + '\n')
    # SDL dispatches an input on the next engine tick; permit two retraces.
    if max(error, live_error) > 2:
        raise SystemExit(f'FAIL: phase differs by {error:.2f} recorded / {live_error:.2f} live retraces')
    print(f'PASS: both 16-position sweeps and the HUD, {len(TIMES)} samples, max {error:.2f} recorded / {live_error:.2f} live retraces apart.')


if __name__ == '__main__':
    main()
