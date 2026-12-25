#!/usr/bin/env python3
"""Check how a DOS talk ends and what it leaves behind, on floppy and CD.

Each case loads a hash-checked floppy save supplied by the user (the "more"
case needs none: it talks in a new game) and plays ordinary clicks of
tests/regression/floppy-talk-rules-*.script in the fast-capture harness. The
expectations come from the original's code (see FINDINGS "Talks and
events"); the original was not run for them. Some states are constructed by
patching a copy of the save (the "scene" and "battle" cases). Needs Pillow.

The cd-* cases run the CD engine on constructed CD saves (--cd-start, see
check_floppy_room_people.cd_save), with the CD's story skipped.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

import dune_save_patch
from check_floppy_battle_compass import box_state
from check_floppy_room_people import FORT, cd_save

CHAPTER_2 = '287b3fd5cf8cb3a3abb5a67c963a15addeb684835a7c1ab041e697ddd4672add'
CHAPTER_3 = 'c48e0da37b65384098dcaf679459f31d062c01a1e754ee331b6a4719e393a78a'
CHAPTER_5 = 'c2622980aeed5838238899a4999e369db648c928162742fbf659a87e361f1266'
# Chapter 2's save with Paul (ds:4, ds:0b) and Jessica (record ds:0fe8, its
# flags ds:0ff7: following; ds:1152 and ds:10) in the COMM room at phase 8.
GATHERING = ((0x04, (0x08,)), (0x0b, (0x08,)), (0x10, (0x12,)), (0x2a, (0x08,)), (0xfe8, (0x08,)),
             (0xff7, (0x62,)), (0x1152, (0x04, 0x01)))
CASES = {
    # TALK TO ME with no line left closes the talk (CS:9f83 -> cd2b): the
    # same place then shows SEE DUNE MAP again.
    'more': {
        'script': 'floppy-talk-rules-more.script',
        'expected': ('command DUKE LETO ATREIDES', 'Talk command: " TALK TO ME "', 'Conversation: over',
                     'command SEE DUNE MAP'),
        'count': {'Conversation: character 0, list 0': 1},
        'summary': 'the talk closes when TALK TO ME finds no line any more',
    },
    'departure': {
        'script': 'floppy-talk-rules-departure.script',
        'sha256': CHAPTER_3,
        'expected': ('Cockpit: destination the desert', 'condition 85,', 'Travel: character 1 stays behind',
                     'checkpoint tr-01-flown'),
        'count': {'stays behind': 1},
        'summary': 'as Paul flies off, Jessica says she stays, and leaves him',
    },
    # A worm called from the open desert: constructed (ds:2a = 0x4f, so that a
    # worm answers, with the chapter 3 save's Jessica following).
    'desert-departure': {
        'script': 'floppy-talk-rules-desert-departure.script',
        'sha256': CHAPTER_3,
        'patch': ((0x2a, (0x4f,)),),
        'config': 'dune_real_time=true\n',
        'expected': ('Desert: Paul walks out of place 0', 'Travel: riding a worm to -2', 'condition 85,',
                     'Characters: character 1 stays in the desert', 'Travel: character 1 stays behind',
                     'Desert: Paul lands'),
        'count': {'stays behind': 1},
        'summary': 'as Paul calls a worm in the desert, Jessica says she stays, and is left there',
    },
    'scene': {
        'script': 'floppy-talk-rules-scene.script',
        'sha256': CHAPTER_2,
        'patch': GATHERING,
        'expected': ('command JESSICA', 'Talk command: " TALK TO ME "', 'Story: chapter -> phase 0xc',
                     'Scene: script 0x1321 starts', 'checkpoint tr-01-line'),
        'count': {'Talk command: " TALK TO ME "': 1},
        'arrows': 'tr-01-line',
        'summary': 'the line that brings the gathering scene starts it at once, the compass as it was',
    },
    'comm': {
        'script': 'floppy-talk-rules-comm.script',
        'sha256': CHAPTER_5,
        'expected': ('checkpoint tr-01-message', 'Tap: conversation page', 'COMM: the message is closed by a click in the view',
                     'checkpoint tr-02-viewed'),
        'summary': 'a click in the view closes a message of the communication room',
    },
    'battle': {
        'script': 'floppy-talk-rules-battle.script',
        'sha256': FORT,
        'patch': ((0x2b, (0x01,)),),
        'expected': ('command JESSICA', 'checkpoint tr-01-closed', 'Tap: room 1: the room is drawn again',
                     'checkpoint tr-02-redrawn'),
        'summary': 'after a talk in a battle a click in the view draws the room again',
    },
}
for name, case in list(CASES.items()):
    CASES['cd-' + name] = dict(case, release='cd')
# The hidden doors are flags above ds:1158, where the CD's start save keeps
# its own: the communication room's passage as chapter 5's save has it, at
# CD offsets.
CASES['cd-comm']['cd_patch'] = ((0x121d, (0xff, 0xff)), (0x122e, (0x0c,)), (0x1247, (0x08,)), (0x124a, (0x07,)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES), help='the rule to check; cd- runs it on the CD')
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder, or for a cd- case the folder with the CD files')
    parser.add_argument('--saves', type=Path, help="folder holding the case's original DUNE21S1.SAV")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--cd-start', type=Path,
                        help='a DUNE37S1.SAV the CD engine wrote at the start of a game (CD cases with a save)')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed = None
    if 'sha256' in case:
        if not args.saves:
            parser.error('this case needs --saves')
        seed = args.saves.resolve(strict=True) / 'DUNE21S1.SAV'
        if not seed.is_file() or hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
            parser.error('--saves does not hold the original save of this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    cd = case.get('release') == 'cd'
    if cd and not (data / 'DNCDPRG.EXE').is_file():
        parser.error('--game-data must be the CD folder (DNCDPRG.EXE) for a CD case')
    if seed and cd:
        if not args.cd_start:
            parser.error('this CD case needs --cd-start')
        (out / 'saves' / 'DUNE37S1.SAV').write_bytes(
            cd_save(args.cd_start.resolve(strict=True).read_bytes(), seed.read_bytes(), case.get('patch', ()),
                    case.get('cd_patch', ())))
    elif seed:
        copied = out / 'saves' / seed.name
        shutil.copyfile(seed, copied)
        if 'patch' in case:
            packed = copied.read_bytes()
            body = dune_save_patch.unpack(packed)
            base = len(body) - 4718
            for offset, values in case['patch']:
                body[base + offset:base + offset + len(values)] = bytes(values)
            copied.write_bytes(dune_save_patch.pack(body, packed))
    script = root / 'tests/regression' / case['script']
    if cd:
        script = script.with_name(script.name.replace('floppy-', 'cd-'))
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n' + ('dune_skip_cd_story=1\n' if cd else '') + case.get('config', ''))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune' if cd else 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    failures = []
    if result.returncode != 0:
        failures.append(f'engine exit {result.returncode}')
    position = 0
    for part in case['expected']:
        found = log.find(part, position)
        if found < 0:
            failures.append(f'missing or out of order: {part!r}')
            break
        position = found + len(part)
    for part, wanted in case.get('count', {}).items():
        if log.count(part) != wanted:
            failures.append(f'{part!r} seen {log.count(part)} times, expected {wanted}')
    if 'arrows' in case:
        picture = out / 'frames' / (case['arrows'] + '.png')
        if not picture.is_file() or box_state(picture) != 'arrows':
            failures.append(f'{picture.name}: the compass is not drawn')
    for failure in failures:
        print('FAIL', failure)
    if not failures:
        print('PASS', case['summary'])
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
