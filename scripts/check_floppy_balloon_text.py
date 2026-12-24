#!/usr/bin/env python3
"""Check the text of the DOS floppy's talk balloons against the original.

Each case walks to a talk with ordinary clicks in the fast-capture harness, from
a new game or from a hash-checked floppy save supplied by the user, and reads
the text of one balloon in the frame. A text row is (first y, last y, left x, right x) of
the balloon's ink in the window; the rows must equal the rows of the original's
capture of the same page, which were measured the same way.

greeting (FINDINGS "The words in a floppy balloon", RP-10): Duke Leto's
greeting in a new game keeps its first line justified.
short-last-line (RP-10): the captain's greeting keeps its justified lines;
only its last line is short.
nine-lines (RP-6): the Fremen's nine-line stillsuit page is one balloon.
empty-line: Duke Leto's "Gurney Halleck has disappeared!" page has a line
break with no word before it, which takes a row (CS:9a84-9a86). The whole box
right of the portrait is compared with the original's capture c13-06-jcome.
troop-report and troop-line: the popup over the map lays out and draws the
contacted troop's line as the balloons do (CS:8768-8777, then 99d3), in ink
0xf0 from the popup's x + 0x49: the report with its empty lines and the lines
a carriage return ends left unjustified (c8-10-ask2), and a justified answer
(c8-10-ask1). The report's "none" stands for the equipment the troop does not
carry, drawn beside "Equipment:" (CS:8951, 8b2f).
german-letters: with the German text the letters below the space (0x15-0x1f,
drawn by CS:97e0) stay in a sentence. The engine's log shows such a byte as a
space: a word with a u umlaut reads "W ste", not "Wste".
small-thought: the thought that ends a Fremen's greeting is in the 7-row font
(dialogue code 0x06, floppy CS:97e8-9810).
dream: the saboteurs' vision talk takes a talk's balloon, the speaker's origin
and margins (floppy CS:9947-99ab). Its save is patched (tests/fidelity
saboteurs-message). The original's frame is shifted row by row by the dream
wave, so the case reads the balloon from the engine's log; the wave removed,
the engine's balloon matched the original's pixels when this was measured.
room-report, map-report and cd-map-report: a troop's report has its equipment
part only while the map is on screen (ds:fb negative, conditions 530-536; CD
532-538). In a room the same troop's report ends before it (conditions 537-543;
CD 539-545). room-report loads a save made on the globe, compares the balloon
with the original's capture c2-07-talk4 and goes on to the hint about a sietch
nearby, which needs a room too (621; the text of capture c2-09-talk6); the other
two start a new game and ask the same troop on the map and then in the room.

A case with a strip also compares the pixels at the balloon's left edge with
the same place of the original's capture, in the six bits a colour channel the
DOS game has: the balloon starts at the speaker's own x (ds:28fe, 9cc3-9ccf),
so no room shows between the speaker and the box. The strips avoid the parts of the
portraits that move. Only their SHA-256 is kept here.

This does not establish real-time pacing. The saves are not in the
repository: for a case that loads one, --saves names the folder that holds it,
and its SHA-256 is checked first.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

import check_floppy_room_people as room_checks
import dune_save_patch

# Leto's greeting in a new game, from the original's capture explore-16-leto-1.png:
# the first line is justified to x 278. The engine before the fix (RP-10) gave
# 266.
GREETING_ROWS = ((49, 56, 136, 278), (59, 67, 136, 192))
# The strips at the balloons' left edges: (first x, first y, end x, end y) and
# the SHA-256 of the pixels in the original's captures named above. The
# engine before the fix started each box 28 columns further right.
GREETING_EDGE = ((100, 16, 124, 102), 'fdfc4c3d67920e40033266c11a914482f021fa846179ac610bce6f1763ed6a93')
CAPTAIN_EDGE = ((84, 16, 108, 102), 'ee6b0b1c2edc79fb6c6a8edd18c00f8d303cbbdaf9a78189fa169bcc9ad071c5')
STILLSUIT_EDGE = ((100, 8, 118, 105), 'fc46967b5188408b85279c329dc2763f0dd09aea257a03148fecb401ef087ac0')
# The day route's save at the start of chapter 7 (day-route-v2/ch06/saves).
CHAPTER7_SAVE_SHA256 = 'd8f88cf2010b78723589dc66c601a98861828898ab04fbdc60ba143ec908ada8'
# From the original's capture c13-06-jcome.png. The engine before the fix had no
# empty line: it drew three rows and one empty row less.
EMPTY_LINE_ROWS = ((31, 39, 136, 285), (51, 59, 136, 286), (61, 69, 136, 286), (71, 77, 136, 205))
EMPTY_LINE_BOX = ((100, 16, 300, 102), 'c234e4d804512b205d22741aba435c756e61a4555d714b5643c6a0f26b850133')
# From the original's captures c8-10-ask2.png and c8-10-ask1.png.
REPORT_ROWS = ((9, 15, 78, 198), (19, 27, 78, 151), (49, 62, 78, 163))
REPORT_BOX = ((72, 4, 232, 57), '34a90f09f6a592f873029a0d3dc0eef81683d5a353ea04ad08c947205ed7b21c')
LINE_ROWS = ((19, 27, 78, 224), (29, 37, 78, 224), (39, 47, 78, 224), (49, 57, 78, 193))
LINE_BOX = ((72, 4, 232, 72), '1ad9c63d84285484ebef81b880e3561905dc94c155fd43cf83ee1764585d297e')
# The chapters run's save at the start of chapter 8 (ch07/saves/DUNE21S1.SAV).
CHAPTER8_SAVE_SHA256 = '5469b02acea5c5adf9dd87e08c9828bec513b44cc5073a2eeb0ed5fe3761fe2a'
# The chapters run's save at the start of chapter 2 (ch01/saves/DUNE21S1.SAV),
# and the original's capture c2-07-talk4.png.
CHAPTER2_SAVE_SHA256 = '9d2ce9ca9c4850c4b4ea9859c99b615e61e78f0929cc5eb34f18bf08c934936b'
ROOM_REPORT_ROWS = ((49, 55, 157, 276), (59, 67, 156, 229))
ROOM_REPORT_BOX = ((190, 16, 316, 102), '93d386c0ed9e0215439b14ca8b117b19922a8f4d434a97f3765a5c6de156fc57')
# DUNE21S1.SAV, the fortress save the captain's case stages (see
# check_floppy_room_people.py). Its captain greets Paul in room 3.
# The original's balloon for the greeting: 44-52, 54-62 and 66-72 are its
# rows; each row's right-most ink is 262, 262 and 136 (the first two are
# justified to 262, the last line is short). The engine before the fix
# (RP-10) gave 247 for the first two rows.
CAPTAIN_ROWS = ((44, 52, 120, 262), (54, 62, 120, 262), (66, 72, 120, 136))
# DUNE21S3.SAV, the Tuono-Tabr save of the original's stillsuit replay (Log 3,
# phase 3, made on arrival). Its nine-line page is one balloon in the original
# (c2-17-f3.png from the reference captures): rows 11-19 to 91-99. The engine
# before RP-6 showed eight rows and sent "at your neck." to a second balloon.
STILLSUIT_SAVE_SHA256 = 'dda6f8463732d91234796099f4ede7fabc6b291276c9e0cbed19fd7d1fc71020'
STILLSUIT_ROWS = ((11, 19, 130, 280), (21, 29, 130, 280), (31, 39, 130, 280), (41, 49, 130, 280),
                  (51, 59, 130, 210), (61, 67, 130, 280), (71, 79, 130, 280), (81, 89, 130, 280),
                  (91, 99, 130, 192))

# c09-01.png from the reference captures: the fourth row is the thought, 7 rows
# high and ending at x 284.
THOUGHT_SAVE_SHA256 = 'a91fba05925cd2996f41ccced6c7e69ee5718d1e3574d092a0185fb9622f8b3e'
THOUGHT_ROWS = ((36, 44, 154, 299), (46, 52, 154, 299), (56, 63, 154, 233), (66, 72, 154, 284))
DREAM_SAVE_SHA256 = '512c72505075530e2c8a58597e0f43d0c185d50d001577d5ba61e71096476747'

# The report on the map, the walk's checkpoint there, then the report in the room.
REPORT_LINES = ('On trial in spice     Equipment: ..."', 'checkpoint mr-04-map-report', 'On trial in spice"')

CASES = {
    'small-thought': {
        'save': 'DUNE21S1.SAV',
        'sha256': THOUGHT_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-talk-thought.script',
        'frame': 'th-01-thought',
        'ink': (16, 0, 0),
        'window': (150, 300, 8, 104),
        'rows': THOUGHT_ROWS,
        'summary': 'the thought in brackets is in the small font',
    },
    'dream': {
        'save': 'DUNE21S1.SAV',
        'sha256': DREAM_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-talk-dream.script',
        'config': 'dune_real_time=true\n',  # the idle wait for a vision runs on the clock
        'log': 'Vision: the balloon from (',
        'ends': '(116, 16) to (316, 102), 2 lines',
        'summary': "the vision talk takes the speaker's balloon",
    },
    'greeting': {
        'save': None,
        'patch': (),
        'script': 'floppy-talk-leto.script',
        'frame': 'lt-01-greeting',
        'ink': (40, 20, 0),
        'window': (118, 296, 8, 104),
        'rows': GREETING_ROWS,
        'edge': GREETING_EDGE,
        'summary': "Leto's greeting keeps its first line justified",
    },
    'short-last-line': {
        'save': 'DUNE21S1.SAV',
        'sha256': room_checks.FORT,
        'patch': room_checks.CAPTAIN_PATCH,
        'patched_sha256': room_checks.CAPTAIN_SHA256,
        'script': 'floppy-room-commands-captain.script',
        'frame': 'cp-10-greeting',
        'ink': (40, 20, 0),
        'window': (118, 296, 8, 104),
        'rows': CAPTAIN_ROWS,
        'edge': CAPTAIN_EDGE,
        'summary': "the captain's greeting keeps its justified lines; only the last line is short",
    },
    'nine-lines': {
        'save': 'DUNE21S3.SAV',
        'sha256': STILLSUIT_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-talk-stillsuit.script',
        'frame': 'ss-03-page',
        'ink': (16, 0, 0),
        'window': (126, 296, 8, 104),
        'rows': STILLSUIT_ROWS,
        'edge': STILLSUIT_EDGE,
        'summary': 'the nine-line stillsuit page is one balloon, as the original shows it',
    },
    'empty-line': {
        'save': 'DUNE21S1.SAV',
        'sha256': CHAPTER7_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-talk-empty-line.script',
        'frame': 'c13-06-jcome',
        'ink': (40, 20, 0),
        'window': (118, 296, 8, 104),
        'rows': EMPTY_LINE_ROWS,
        'edge': EMPTY_LINE_BOX,
        'summary': 'a line break with no word before it takes a row, as the original shows it',
    },
    'troop-report': {
        'save': 'DUNE21S1.SAV',
        'sha256': CHAPTER8_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-troop-report.script',
        'frame': 'c8-10-ask2',
        'ink': (12, 28, 48),
        'window': (78, 229, 8, 71),
        'rows': REPORT_ROWS,
        'edge': REPORT_BOX,
        'summary': "the troop's report is laid out as the original shows it",
    },
    'troop-line': {
        'save': 'DUNE21S1.SAV',
        'sha256': CHAPTER8_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-troop-report.script',
        'frame': 'c8-10-ask1',
        'ink': (12, 28, 48),
        'window': (78, 229, 8, 71),
        'rows': LINE_ROWS,
        'edge': LINE_BOX,
        'summary': "the troop's justified answer is laid out as the original shows it",
    },
    'german-letters': {
        'save': 'DUNE21S1.SAV',
        'sha256': CHAPTER8_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'config': 'dune_language=3\n',
        'script': 'floppy-troop-report.script',
        'frame': 'c8-10-ask2',
        'log': 'von W ste bedeckt',
        'summary': 'the German sentences keep their letters below the space',
    },
    'room-report': {
        'save': 'DUNE21S1.SAV',
        'sha256': CHAPTER2_SAVE_SHA256,
        'patch': (),
        'patched_sha256': None,
        'script': 'floppy-room-report.script',
        'frame': 'c2-07-talk4',
        'ink': (16, 0, 0),
        'window': (154, 296, 16, 104),
        'rows': ROOM_REPORT_ROWS,
        'edge': ROOM_REPORT_BOX,
        'log': ('On trial in spice"', 'There is a sietch not far from here eastwards"'),
        'summary': "a troop's report in a room has no equipment part, as the original shows it",
    },
    'map-report': {
        'save': None,
        'patch': (),
        'script': 'floppy-map-report.script',
        'frame': 'mr-07-room-report',
        'log': REPORT_LINES,
        'summary': "a troop's report has its equipment part on the map only",
    },
    'cd-map-report': {
        'save': None,
        'patch': (),
        'script': 'cd-map-report.script',
        'frame': 'mr-07-room-report',
        'log': REPORT_LINES,
        'summary': "a troop's report has its equipment part on the map only (--game-data: the CD's folder)",
    },
}


def ink_rows(path, ink, left, right, top, bottom):
    """The text rows in a window: (first y, last y, left x, right x) of the ink in each run of rows."""
    pixels = Image.open(path).convert('RGB').load()
    found, start = [], None
    for y in range(top, bottom + 1):
        xs = [x for x in range(left, right + 1) if pixels[x, y] == ink]
        if xs and start is None:
            start, x_low, x_high = y, min(xs), max(xs)
        elif xs:
            x_low, x_high = min(x_low, min(xs)), max(x_high, max(xs))
        elif start is not None:
            found.append((start, y - 1, x_low, x_high))
            start = None
    if start is not None:
        found.append((start, bottom, x_low, x_high))
    return tuple(found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, help='folder holding the case\'s save, if it loads one (see the case)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    seed = None
    if case['save']:
        if not args.saves:
            parser.error(f'{args.case} needs --saves')
        seed = args.saves.resolve(strict=True) / case['save']
        if not seed.is_file():
            parser.error(f'saves needs {case["save"]}')
        if hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
            parser.error(f'{case["save"]} does not match the retained original save for this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    if seed:
        copied = out / 'saves' / case['save']
        shutil.copyfile(seed, copied)
        if case['patch']:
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
    if 'ends' in case:  # the balloon is read from the log alone: no frame is compared
        log = log_path.read_text(errors='replace') if log_path.is_file() else ''
        line = next((row for row in log.splitlines() if case['log'] in row), None)
        if result.returncode or line is None or not line.endswith(case['ends']):
            print(f'FAIL {args.case}: engine exit {result.returncode}; balloon line {line!r}; artifacts: {out}',
                  file=sys.stderr)
            return 1
        print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
        return 0
    frame = out / 'frames' / (case['frame'] + '.png')
    if not frame.is_file():
        print(f'FAIL {args.case}: engine exit {result.returncode}; no frame {case["frame"]}; artifacts: {out}',
              file=sys.stderr)
        return 1
    if 'log' in case:
        lines = case['log'] if isinstance(case['log'], tuple) else (case['log'],)
        text, position = log_path.read_bytes(), 0
        for line in lines:  # in this order
            position = text.find(line.encode(), position)
            if position < 0:
                break
        if result.returncode or position < 0:
            print(f'FAIL {args.case}: engine exit {result.returncode}; the log has no "{line}"; artifacts: {out}',
                  file=sys.stderr)
            return 1
        if 'window' not in case:
            print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
            return 0
    left, right, top, bottom = case['window']
    rows = ink_rows(frame, case['ink'], left, right, top, bottom)
    if 'edge' in case:
        box, expected = case['edge']
        strip = Image.open(frame).convert('RGB').crop(box).point(lambda value: value >> 2)
        edge = hashlib.sha256(strip.tobytes()).hexdigest()
        if edge != expected:
            print(f'FAIL {args.case}: the pixels in {box} are not the original\'s; artifacts: {out}',
                  file=sys.stderr)
            return 1
    if result.returncode or rows != case['rows']:
        print(f'FAIL {args.case}: engine exit {result.returncode}; rows {rows} not the original\'s {case["rows"]}; '
              f'artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {case["summary"]} ({len(rows)} rows); artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
