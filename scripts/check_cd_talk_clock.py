#!/usr/bin/env python3
"""Check that the DOS clock runs through a room talk (DOS CD and floppy).

The executables' timer (floppy CS:e915-e934 with ds:2c74, CD seg000:ef84
with ds:2788) is paused only by the places that call floppy CS:b19e (CD
seg000:b2b9): the mirror (1273 [0ea6]), a scene (1b13 [177e]), the dream
(2f22 [2c5d]), the book (ae82 [aeec]) and the menu (b18f [b2aa]), and by the
pause box (d862 [de8e]). A talk is none of them, so the clock keeps running
in it.

CD: the case starts from the original CD program's own new-game save
(DUNE37S0.SAV, checked by SHA-256), unpatched: the Duke in the throne room is
tapped and his talk stays up for 130 s, then it is closed and the game is
saved. The time word (ds:2) was 2 at the load and must be at least 4 in the
save (two periods of about 60 s).

Both releases ("contact" cases): a troop is contacted from the map first and
the contact closed (CUT CONTACT); then the chief in the room is talked to for
75 s, and the time word of a save made before the talk and one made after it
must differ. The engine writes a new game's log, and a copy of it is loaded in
which troop 1 is a hired troop at place 11, a sietch, Paul stands in its
room 2 and troops are within reach of CONTACT FREMEN TROOPS. The engine
before stopped the clock in every such talk after a contact from the map. No
game data is kept. The expectations come from the code, which was read; the
original program was not run.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import dune_save_patch

SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
BODY_BYTES, DATA_BYTES = 22138, 4705
TIME_AT_LOAD, MIN_PERIODS = 2, 2
# Save prefix, data segment length, the globe's SAVE GAME and LOAD GAME rows,
# the contact range's word in the save (ds:1174 floppy, ds:1176 CD), the row
# of the Fremen Chief in the room (the CD lists " Mixer Panel" first) and of
# STOP TALKING in his talk (the CD has " WHAT ? " above it).
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 187, 0x1174, 171, 179),
            'cd': ('DUNE37S', 4705, 187, 179, 0x1176, 179, 187)}
# Place 11's record (ds:100 + 11 * 28), troop 1's and troop 3's (ds:8aa + 27 k).
PLACE, TROOP_1, TROOP_3 = 0x100 + 11 * 28, 0x8aa, 0x8aa + 2 * 27


def run(engine, data, out, script, seeds, release, real_time, extra=''):
    """One engine run of the script's text; the log's text."""
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    for name, packed in seeds.items():
        (out / 'saves' / name).write_bytes(packed)
    (out / 'input.script').write_text(script)
    config = ('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\ndune_rng_seed=1\ndune_no_music=1\n'
              'dune_language=1\n' + ('dune_real_time=1\n' if real_time else '') + 'savepath=' + str(out / 'saves') + '\n'
              'dune_checkpoint_dir=' + str(out / 'frames') + '\ndune_input=' + str(out / 'input.script') + '\n' + extra)
    (out / 'game.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    result = None
    for _ in range(3):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(out / 'game.ini'), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=400)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    return result.returncode, log


def time_word(path, size):
    body = dune_save_patch.unpack(path.read_bytes())
    return body[len(body) - size + 2] | body[len(body) - size + 3] << 8


def throne_room(engine, data, out, packed, root):
    """The CD's unpatched new-game save: the Duke's talk up for 130 s."""
    script = (root / 'tests/regression/cd-talk-clock.script').read_text()
    code, _ = run(engine, data, out, script, {'DUNE37S1.SAV': packed}, 'cd', True,
                  'dune_floppy_start=99\ndune_intro_start=99\n')
    wrong = []
    if code:
        wrong.append(f'engine exit {code}')
    saved = out / 'saves' / 'DUNE37S2.SAV'
    if not saved.is_file():
        wrong.append('no save written')
    else:
        time = time_word(saved, DATA_BYTES)
        if time < TIME_AT_LOAD + MIN_PERIODS:
            wrong.append(f'time word {time} after the talk; expected at least {TIME_AT_LOAD + MIN_PERIODS}')
    return wrong


def contact(engine, data, out, release):
    """A troop contacted from the map, then a chief's talk in a room."""
    prefix, size, save_row, load_row, contact_range, chief_row, stop_row = RELEASES[release]

    def click(x, y):
        return f'click left {x} {y}\nwait 1000\n'

    to_globe = click(160, 163) + click(35, 176)
    extra = 'dune_floppy_start=99\ndune_intro_start=99\n' + ('dune_skip_cd_story=1\n' if release == 'cd' else '')
    run(engine, data, out / 'new', 'wait 1000\n' + to_globe + click(160, save_row) + click(160, 163) + 'quit\n', {},
        release, False, extra)
    start = out / 'new' / 'saves' / (prefix + '1.SAV')
    if not start.is_file():
        return ['the engine wrote no start save (see %s)' % (out / 'new')]
    packed = start.read_bytes()
    body = dune_save_patch.unpack(packed)
    base = len(body) - size
    body[base + PLACE + 10] = (body[base + PLACE + 10] & 0x7f) | 0x10  # visited
    # Troop 1 leaves its place (the head of that place's chain) for place 11,
    # in troop 3's stead, hired and training for the army.
    mine = base + TROOP_1
    left = body[mine + 4] | body[mine + 5] << 8
    assert body[base + left + 9] == 1
    body[base + left + 9] = body[mine + 1]
    body[mine + 1] = body[base + TROOP_3 + 1]
    body[mine + 4:mine + 10] = body[base + TROOP_3 + 4:base + TROOP_3 + 10]
    body[base + PLACE + 9] = 1
    body[mine + 3] = 4
    body[base + 0x28] = 1  # one troop works for the Atreides
    body[base + contact_range] = 0xff
    body[base + 0x2a] = 5
    # Paul in room 2 of place 11 (the fields a load reads).
    kind = body[base + PLACE + 8]
    body[base + 4] = body[base + 0x0b] = 2
    body[base + 5] = body[base + 8] = kind
    body[base + 7] = 11 + 1
    body[base + 0x114e] = PLACE & 0xff
    body[base + 0x114f] = PLACE >> 8

    save = click(35, 176) + click(160, save_row)
    script = ('wait 3000\n' + to_globe + click(160, load_row) + click(160, 163) + click(160, 163)
              + click(160, 171)  # CONTACT FREMEN TROOPS
              + click(160, 195)  # CUT CONTACT
              + save + click(160, 171) + click(160, 163)  # Log 2, EXIT GLOBE
              + click(160, 163)  # EXIT MAPS: the sietch's room
              + click(160, chief_row)  # the Fremen Chief
              + 'wait 75000\n' + click(160, stop_row)  # STOP TALKING
              # The head and the panel's fold; a click made and gone while
              # they run is not a click to the original.
              + 'wait 2000\n'
              + click(160, 163) + save + click(160, 163) + 'quit\n')  # Log 1 again
    shown = out / 'talk'
    code, log = run(engine, data, shown, script, {prefix + '1.SAV': bytes(dune_save_patch.pack(body, packed))},
                    release, True, extra)
    wrong = []
    if code:
        wrong.append(f'engine exit {code}')
    position = 0
    for line in ('Map command: CONTACT FREMEN TROOPS', 'Troops: orders for troop 1', 'Troop command: CUT CONTACT',
                 'command Fremen Chief', 'Talk command: STOP TALKING'):
        found = log.find(line, position)
        if found < 0:
            return wrong + ['the log has no "%s" in order (see %s)' % (line, shown)]
        position = found + len(line)
    before, after = (shown / 'saves' / (prefix + slot + '.SAV') for slot in ('2', '1'))
    if not before.is_file() or log.count('.SAV written') != 2:
        return wrong + ['the saves round the talk were not written (see %s)' % shown]
    passed = time_word(after, size) - time_word(before, size)
    if passed < 1:
        wrong.append('the time word moved %d periods over a 75 s talk after a map contact (see %s)' % (passed, shown))
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--original-save', type=Path, required=True, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--game-data', type=Path, help='the floppy folder: its contact case too')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.cd_data.resolve(strict=True)
    packed = args.original_save.read_bytes()
    if hashlib.sha256(packed).hexdigest() != SAVE_SHA256:
        parser.error('unexpected original save')
    if len(dune_save_patch.unpack(packed)) != BODY_BYTES:
        parser.error('unexpected save layout')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    wrong = ['cd throne room: ' + w for w in throne_room(engine, data, out / 'throne', packed, root)]
    releases = [('cd', data)] + ([('floppy', args.game_data.resolve(strict=True))] if args.game_data else [])
    for release, folder in releases:
        wrong += ['%s contact: %s' % (release, w) for w in contact(engine, folder, out / (release + '-contact'), release)]
    if wrong:
        print('FAIL cd talk clock: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print('PASS cd talk clock: the clock ran through the talks (CD throne room; after a map contact: '
          + ', '.join(r for r, _ in releases) + f'); artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
