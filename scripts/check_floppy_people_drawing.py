#!/usr/bin/env python3
"""Check how the DOS floppy engine draws people in rooms and talks against the original.

Each case loads a hash-checked floppy save supplied by the user, walks with
ordinary clicks in the fast-capture harness and compares rectangles of the
engine's checkpoint pictures with the original executable's captured
pictures. Only the SHA-256 of each rectangle in the original's 6-bit colours
is kept here; the capture it was taken from is named beside it. This does not
establish real-time pacing, animation timing or the other releases.

Needs Pillow.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

from check_floppy_room_people import CAPTAIN_PATCH, CAPTAIN_SHA256
import dune_save_patch

# The original's own save of the speedrun's second day
# (captures/chapters/day-route-v2/ch02/saves/DUNE21S1.SAV).
DAY2 = '287b3fd5cf8cb3a3abb5a67c963a15addeb684835a7c1ab041e697ddd4672add'
# The save made in the held Arrakeen-Timin fortress, as for the room checks.
FORT = 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447'
# The part of the zoomed room to the right of the Fremen's portrait and below
# the balloon, the same in the original before and after the rally.
BEHIND_FREMAN = (230, 112, 320, 150)
FORT_ZOOM = '822b84e088bb41444179b0abbb07fa0bf93f62bfbbde92f80face7a3b0c5779f'
# The staged captain room, as for the room checks (a constructed state): the
# part right of a follower's portrait and below the balloon, where the chief
# and the captain stand.
BESIDE_FOLLOWER = (140, 106, 320, 150)
# What a follower's portrait and the room behind him fill after the talk, on
# both sides of the original's pointer at (160,80): cp-15-view.
PORTRAIT_LEFT, PORTRAIT_RIGHT = (0, 0, 159, 152), (170, 0, 320, 152)
JESSICA_LEFT = '199d467207a8f2241cbe8afaea9931aec4c960b745d482576a18cf965b9ecdbc'
JESSICA_RIGHT = 'ffc7ac7848fba6ec34bfd2857defaaf7991773358ae25d41cb2e33fa01427f2a'
VIEW = (0, 0, 320, 152)
# The room after a talk that draws it again: cp-11-room3.
ROOM_3 = '0982b27061ab66e15d181ba2d6bb99b5e3b3e2b706b0f32b8973a21cb5c3f21c'
# The captain's hands, left of the balloon.
CAPTAIN_HANDS = (30, 85, 104, 125)
# The panel's two boxes for the people who travel with Paul.
COMPANION_BOXES = (35, 182, 80, 197)

# The patched Chani rescue save of the fidelity runs (tests/fidelity
# chani-rescue: not a state the original produced itself).
RESCUE = '687f7387c4f83fe0a9cfa6ece3acc9bef85421120cdccdecbf7d6940b4f46ec3'

# The second day's save (DAY2, also captures/chapters/ch02/saves), patched to stand Paul in the palace corridor at phase 6
# with Jessica following: ds:2a, ds:4-8, ds:0b, ds:10, ds:114e, ds:1153 and
# her record. A constructed state.
DOOR_PATCH = ((0x2a, (6,)), (0x04, (7, 0x20, 0x80, 1, 0x20)), (0x0b, (7,)), (0x10, (0x12, 0x00)),
              (0x114e, (0x00, 0x01)), (0x1153, (1,)), (0xfe8, (7,)), (0xff7, (0x62,)))
DOOR_SHA256 = '8ab1ed86525686168307a3b2a3651bb1e17bab4f521c45d0f0561978f31dfbc9'
# The compass box.
COMPASS = (255, 163, 295, 192)

CASES = {
    # The line that opens the hidden door lights the left arrow under it.
    # Original: chapters/ch03/c3-27-feel2.
    'hidden-door': {
        'script': 'floppy-hidden-door.script',
        'sha256': DAY2,
        'patch': DOOR_PATCH,
        'patched_sha256': DOOR_SHA256,
        'expected': ('There is a hidden door on the left', 'Story: chapter -> phase 0x8'),
        'pictures': (('hd-01-door', COMPASS, '4a2cdcdc304ceb669e5fd9b28d4ad2b534b5718ec60fa34fdbb4815b71d34275'),),
        'summary': "the hidden door's arrow lights under the line that opens it",
    },
    # A companion who joins blinks in his box: the counter starts at 16 and an
    # odd one leaves the box empty (floppy CS:a16a, d1ab). The original's
    # memory beside ch-4-room of the rescue holds 07 for box 1.
    'new-companion': {
        'script': 'floppy-companion-blink.script',
        'sha256': RESCUE,
        'config': 'dune_real_time=true\n',  # capture runs do not blink
        'expected': ('Talk command: STOP TALKING', 'Panel: companion box 1 blinks')
                    + tuple(f"Panel: companion boxes' counters 00 {step:02x}" for step in range(15, -1, -1)),
        'pictures': (),
        'summary': 'the box of a new companion blinks eight times',
    },
    # The green Fremen chief (PERS figure 16) has head and hands in the second
    # of his two frames. Original: day-route-v2/ch02/c2-t5-room.
    'standing-figure': {
        'script': 'floppy-people-drawing-stand.script',
        'sha256': DAY2,
        'pictures': (
            ('room', (0, 0, 320, 152), 'e603d0acd3422c17a5f13063a34df1a2d477121ae045b199a2bd6c4a50fbf78d'),
        ),
        'summary': 'a standing person is drawn with both of his PERS frames',
    },
    # RALLY ME turns the menu to the new chief; the original zoomed when the
    # talk opened and does not again. Original: fr-11-fremen, fr-12-rally and
    # fr-13-next of the fortress replay.
    'recruit-zoom': {
        'script': 'floppy-room-commands-held-fort-rally.script',
        'sha256': FORT,
        'expected': ('command Fremen', 'Talk command: " RALLY ME "', 'Troops: troop 30 rallied'),
        'pictures': (
            ('fr-11-fremen', BEHIND_FREMAN, FORT_ZOOM),
            ('fr-12-rally', BEHIND_FREMAN, FORT_ZOOM),
            ('fr-13-next', BEHIND_FREMAN, FORT_ZOOM),
        ),
        'summary': 'the zoomed room stays put when the recruitment is accepted',
    },
    # Jessica and Chani follow Paul and have no marker: the room stays as it
    # is behind them, and their portraits stay on it after the talk. Original:
    # cp-13 to cp-19 of the staged captain replay. In cp-18 the portrait's
    # eyes and mouth have moved on, so only what lies beside them is compared.
    'follower-talk': {
        'script': 'floppy-room-commands-captain.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': ('command JESSICA', 'command CHANI'),
        'pictures': (
            ('cp-13-jessica', BESIDE_FOLLOWER, '18d97c6cb4706087118320e987e26acf95e7c66c55a68ec8fee2ad4e225c5c13'),
            ('cp-16-chani', BESIDE_FOLLOWER, 'b9bfa70ad5a0f46be4add09cd0eadfe66484278231f731b6dc4affe97989b959'),
            ('cp-15-view', PORTRAIT_LEFT, JESSICA_LEFT),
            ('cp-15-view', PORTRAIT_RIGHT, JESSICA_RIGHT),
            ('cp-18-view', PORTRAIT_RIGHT, '4aaa377085a381c70c9f8bd744ac838f303c5810dfa7217eb28740a61531eacc'),
            ('cp-18-view', (0, 100, 159, 152), 'a8e312feb2ce72a730a35162639f9cb5bd5165735333cb5c4eb8f81e7e41f0b0'),
            ('cp-19-page1', VIEW, '35b88573b864fd8bd045ca83491621b1cf7d954793a1f06371dbcb11074f7794'),
        ),
        'summary': 'a follower talks before the people of the room, and his portrait stays after the talk',
    },
    # The same walk with more clicks: what keeps the portrait and what takes
    # it away. The original's pictures are those of the captain replay (the
    # portrait of cp-15, the room of cp-11); the period, the second talk and
    # the two redraws were read from its code (floppy CS:1ed3, 9f28, 9efb),
    # not replayed.
    'follower-portrait': {
        'script': 'floppy-people-drawing-portrait.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': ('command JESSICA', 'Harness: 1 periods pass', 'command   Others...', 'portrait at (60, 60) -> ',
                     'Talk command: STOP TALKING', 'the room is drawn again', 'command   Others...', 'command JESSICA',
                     'command SEE DUNE MAP'),
        'pictures': tuple((name, box, expected) for name in ('fp-01-closed', 'fp-02-period', 'fp-03-page1', 'fp-04-again')
                          for box, expected in ((PORTRAIT_LEFT, JESSICA_LEFT), (PORTRAIT_RIGHT, JESSICA_RIGHT)))
                    + (('fp-05-redrawn', VIEW, ROOM_3), ('fp-06-map-back', VIEW, ROOM_3)),
        'summary': 'the portrait outlasts a period and the pages of rows, can be clicked, and goes with a redraw',
    },
    # Both companions have overpowered the captain: his hands are cuffed.
    # Original: cp-20 and cp-22 of the staged captain replay.
    'cuffed-captain': {
        'script': 'floppy-room-commands-captain.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': ('command Harkonnen Captain', 'Aaarrg!'),
        'pictures': (
            ('cp-20-captain', CAPTAIN_HANDS, 'd5ecdd233e6025b2ae9bb68a6bb1afcb41e1b82eda16f4f5efa6dcdf648fbc4d'),
            ('cp-22', CAPTAIN_HANDS, 'd5ecdd233e6025b2ae9bb68a6bb1afcb41e1b82eda16f4f5efa6dcdf648fbc4d'),
        ),
        'summary': 'the overpowered captain is shown with cuffed hands',
    },
    # Jessica and Chani travel with Paul: the panel shows the empty box behind
    # each face. Original: cp-11-room3 and cp-20-captain of the staged captain
    # replay.
    'companion-boxes': {
        'script': 'floppy-room-commands-captain.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'pictures': (
            ('cp-11-room3', COMPANION_BOXES, '2e5b51eda80439e2fc063c2218dfd75cb9f4fcb8cde9aca43a79ff418fbc3f22'),
            ('cp-20-captain', COMPANION_BOXES, '2e5b51eda80439e2fc063c2218dfd75cb9f4fcb8cde9aca43a79ff418fbc3f22'),
        ),
        'summary': 'the empty box shows behind the faces of the companions in the panel',
    },
}


def six_bit_hash(path, box):
    """SHA-256 of a rectangle of a 320x200 picture in VGA 6-bit colours."""
    with Image.open(path) as image:
        picture = image.convert('RGB')
    if picture.size != (320, 200):
        return 'not 320x200'
    return hashlib.sha256(bytes(value >> 2 for value in picture.crop(box).tobytes())).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, required=True, help='folder holding the original DUNE21S1.SAV')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed = args.saves.resolve(strict=True) / 'DUNE21S1.SAV'
    if not seed.is_file():
        parser.error('saves needs DUNE21S1.SAV')
    if hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
        parser.error('slot 1 does not match the retained original save for this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    copied = out / 'saves' / seed.name
    shutil.copyfile(seed, copied)
    if 'patch' in case:
        packed = copied.read_bytes()
        body = dune_save_patch.unpack(packed)
        base = len(body) - 4718
        for offset, values in case['patch']:
            body[base + offset:base + offset + len(values)] = bytes(values)
        copied.write_bytes(dune_save_patch.pack(body, packed))
        if hashlib.sha256(copied.read_bytes()).hexdigest() != case['patched_sha256']:
            parser.error('the staged save differs from the one replayed in the original')
    script = root / 'tests/regression' / case['script']
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n' + case.get('config', ''))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position = 0
    missing = []
    for part in case.get('expected', ()):
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    differing = []
    for checkpoint, box, expected in case['pictures']:
        picture = out / 'frames' / (checkpoint + '.png')
        if not picture.is_file() or six_bit_hash(picture, box) != expected:
            differing.append(f'{checkpoint} {box}')
    if result.returncode or missing or differing:
        print(f'FAIL {args.case}: engine exit {result.returncode}; missing or out of order {missing}; '
              f'differing from the original {differing}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
