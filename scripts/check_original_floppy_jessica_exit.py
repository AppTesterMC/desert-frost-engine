#!/usr/bin/env python3
"""Replay Jessica's refusal to leave Gurney in the original floppy hidden room.

In the original DOS game, find Gurney with Jessica following, finish Gurney's
dialogue and use the globe to save Log 1 before speaking with Jessica. Pass
that Log 1, the extracted floppy data and the engine to this check.
"""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from dune_save_patch import unpack


INPUT = """wait 500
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
checkpoint before-refusal
click left 258 177
wait 2300
checkpoint after-refusal
click left 160 171
wait 2600
click left 20 20
wait 2500
click left 20 20
wait 2500
click left 258 177
wait 2500
checkpoint after-arrangement
quit
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('floppy_data', type=Path)
    parser.add_argument('room11_save', type=Path)
    args = parser.parse_args()
    state = unpack(args.room11_save.read_bytes())[-4718:]
    # Room 11, before the next Gurney chapter. Jessica follows Paul (bit 6),
    # but the previous speaker's cached flags do not have that bit.
    if not (state[0x0b] == 11 and state[0x2a] < 0x24 and
            state[0xfd8 + 16 + 15] & 0x40 and not state[0x18] & 0x40):
        parser.error('Expected a hidden-room save with Jessica following and Gurney as the previous speaker')

    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        saves = work / 'saves'
        saves.mkdir()
        (work / 'frames').mkdir()
        shutil.copyfile(args.room11_save, saves / 'DUNE21S1.SAV')
        (work / 'exit.script').write_text(INPUT)
        config = work / 'game.ini'
        config.write_text('[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n'
                          'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\n'
                          f'savepath={saves}\ndune_checkpoint_dir={work}/frames\ndune_input={work}/exit.script\n')
        subprocess.run([args.binary.resolve(), '-c', config, '--gfx-mode=surfacesdl', '--no-fullscreen',
                        '--path=' + str(args.floppy_data.resolve()), 'dune'], check=True, timeout=100,
                       env=dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy', SDL_RENDER_DRIVER='software'))
        log = (saves / 'dune-ios.log').read_text()
        before, first, rest = log.partition('checkpoint before-refusal')
        action, last, agreement = rest.partition('checkpoint after-refusal')
        expected = ['Tap: room 11 at (258, 177) -> left', 'character 1 speaks as Paul leaves for room 7',
                    'entry 744, condition 88, sentence 105, action 2', 'Room: the move is interrupted']
        if not (first and last and 'Room 11 of place 0' in before and all(s in action for s in expected)
                and 'Room 7 of place 0' not in action):
            raise SystemExit('FAIL: ' + action.strip())
        if not ('entry 824, condition 63, sentence 122' in agreement and
                'Room 7 of place 0' in agreement and 'checkpoint after-arrangement' in agreement):
            raise SystemExit('FAIL: Jessica did not stay behind when Paul returned to the corridor.')
    print('PASS: Jessica stops the exit, stays with Gurney when asked, and lets Paul leave.')


if __name__ == '__main__':
    main()
