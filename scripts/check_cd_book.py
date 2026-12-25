#!/usr/bin/env python3
"""Check the book of the DOS CD release against the original CD program.

The engine plays the original CD data headless. The save cases start from the
original CD program's own saves (checked by SHA-256), supplied by the user:
--new-save the DUNE37S0.SAV of a new game, --day-save the DUNE37S3.SAV of the
day-one route (four journal lines). A picture is compared as the
SHA-256 of a rectangle in VGA 6-bit colours; the hashes below are those of the
pictures the original CD program drew (the explore tour: the book's cover and
first page), so no game picture is kept here.

- rows: the command box reads ALL TOPICS, TOPIC: PAUL ON DUNE, TOPIC: SPICE,
  TOPIC: THE FREMEN (both grey on day one) and Close book, which closes it
  (menu ds:2034, grey rows seg000:af00-af25).
- page: the first page of a new game's book is the original's: one line to a
  page between x 60 and 270, black letters, the capital, the ornament, the
  number (b039-b103).
- header: a spoken line's header ("And the Duke said to Paul:") stands on a
  line of its own: its carriage return stays in the text (88f1, b13d). The
  day-one save's third line. From the code; no capture has such a page.
- letters: the Spanish text (dune_language=6) keeps its accented letters,
  bytes below 0x15 that the CD draws like any other (8bee-8c41).
- panel: the open book's panel is the original's: no companion boxes, the
  compass box with its empty frame.
- turn: the cover's and the pages' clicks: the two halves of the open book
  turn (ds:1e28, 1e36) over their whole height, the panel's book record being
  off while the book is open (af26); the first page turns back to the cover,
  the cover opens at the page last seen, past the last page the CD plays
  CREDITS.HNM, and the rest of the book's block and the compass frame close.
- clip: the film strip of the first page plays IRULAN.HNM (ds:1c28, table
  ds:2426) and the page comes back; the whole view equals the original's.
- read: a journal word's entry is at dialogue base + 2 + 4 x index (b164): a
  new game's book reads the two lines the start-up recorded.
- record: the book holds the recorded lines only (no encyclopedia paragraph
  twice), and Duke Leto's talk on day one records one line: the cursor ds:11bd
  of the saved game goes from 0xae to 0xb0, as in the original's data segment
  (the regression tour).
- save: an original save loads with its own journal, and the engine writes the
  162 bytes cs:aa (b454) and the cursor back as it read them.
- older: an engine save from before the journal was saved (no words, cursor
  0xaa) still shows its lines, and is saved with them.
- order: a constructed save (Duke Leto's first line given action 12 and topic
  bit 0x0c, the next encyclopedia entry no condition): the line the trigger
  records comes before the line that raised the phase. A second one gives the
  line only topic bit 0x10, which the CD does not record. From the code; these
  were not replayed in the original.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys

from PIL import Image

import dune_save_patch

# The original's pictures, as rectangles (x0, y0, x1, y1): explore-02-book.
COMMAND_BOX = (92, 159, 228, 199)
COVER_COMMANDS_SHA256 = '90886e81c783736fb0182cdf675dc79864f0aff4e9a59daa082fa0fd8293e035'

# explore-02-book's view and explore-03-book-politics, the first page.
VIEW = (0, 0, 320, 152)
COVER_SHA256 = '548923ea05b100985c41b2b43389c74ae59439dd791b43c19b9f271ee0b3d53c'
PAGE_SHA256 = '4554d08efc107865d12385654ed1ef5abe3809e0a1d3b87c3e8c2a1e5c142fb9'

# explore-04-book-paul-on-dune: the panel's left and right blocks.
LEFT_BLOCK, LEFT_SHA256 = (0, 152, 92, 200), 'f9966074f57816296b5dd1685a2cb484bc744364c1a8fa5e0012286f1697210e'
COMPASS_BOX, COMPASS_SHA256 = (254, 162, 297, 194), '3a9820a58c9d7030b45a7204b33acb99708d4839606a06890f460ad1306e7cd4'

NEW_GAME = 'wait 500\n'
OPEN_BOOK = 'click left 48 166\nwait 200\n'
# The pointer is parked outside every compared rectangle before a picture.
PICTURE = 'move 319 199\nwait 20\ncheckpoint {}\n'


def click(x, y, wait=200):
    return 'click left %d %d\nwait %d\n' % (x, y, wait)


def six_bit_hash(path, box):
    """SHA-256 of a rectangle of a 320x200 picture in VGA 6-bit colours."""
    if not path.is_file():
        return 'no picture'
    with Image.open(path) as image:
        picture = image.convert('RGB')
    if picture.size != (320, 200):
        return 'not 320x200'
    return hashlib.sha256(bytes(value >> 2 for value in picture.crop(box).tobytes())).hexdigest()


class Run:
    """One engine run on the CD data with its own save folder."""

    def __init__(self, engine, data, out, script, saves=(), extra=''):
        self.out = out
        (out / 'saves').mkdir(parents=True)
        (out / 'frames').mkdir()
        for name, content in saves:
            (out / 'saves' / name).write_bytes(content)
        (out / 'input.script').write_text(script + 'quit\n')
        config = out / 'game.ini'
        config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                          'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                          'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                          'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                          'dune_input=' + str(out / 'input.script') + '\n' + extra)
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
        log = out / 'saves' / 'dune-ios.log'
        for attempt in range(5):
            with (out / 'stdout.log').open('w') as stream:
                result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                         '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                        cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=200)
            if result.returncode == 0 or log.is_file():
                break
        for audio in out.rglob('audio.raw'):
            audio.unlink()
        self.code = result.returncode
        self.log = log.read_text(errors='replace') if log.is_file() else ''

    def picture(self, name):
        return self.out / 'frames' / (name + '.png')


def in_order(log, parts, wrong):
    position = 0
    for part in parts:
        found = log.find(part, position)
        if found < 0:
            wrong.append('missing or out of order: ' + part)
            return
        position = found + len(part)


def same(run, name, box, expected, what, wrong):
    found = six_bit_hash(run.picture(name), box)
    if found != expected:
        wrong.append('%s differs from the original (%s)' % (what, found))


LETO = click(160, 179) + click(160, 80) + click(160, 80) + click(160, 80)
# The globe's menu, SAVE GAME, Log 2 (DUNE37S2.SAV).
SAVE = click(160, 163) + click(35, 176) + click(160, 187) + click(160, 171)
SAVE_SLOT = 'DUNE37S2.SAV'
BODY_BYTES, DATA_BYTES, JOURNAL, JOURNAL_BYTES, CURSOR = 22138, 4705, 0x317f, 0xa2, 0x11bd


def saved(run, wrong):
    """(journal words as far as the block goes, the cursor ds:11bd) of the save."""
    path = run.out / 'saves' / SAVE_SLOT
    body = dune_save_patch.unpack(path.read_bytes()) if path.is_file() else b''
    if len(body) != BODY_BYTES:
        wrong.append('no save in the original layout')
        return [], 0
    words = struct.unpack_from('<%dH' % (JOURNAL_BYTES // 2), body, JOURNAL)
    return list(words), struct.unpack_from('<H', body, len(body) - DATA_BYTES + CURSOR)[0]


NEW_SAVE_SHA256 = '66b1ce5359fcc67500d5c99520d26d510e22f631970c735cc136452e0f7fb381'
DAY_SAVE_SHA256 = 'a7296c80156c7af3079ee39b4b678a37dfc0d573e1bfe652fd6f969f434e47cc'
DIALOGUE = JOURNAL + JOURNAL_BYTES
LETO_LINE, NEXT_PARAGRAPH = 290, 4450
# The globe's menu, LOAD GAME, Log 1 (DUNE37S1.SAV), and back to the palace.
LOAD = click(160, 163) + click(35, 176) + click(160, 179) + click(160, 163) + click(160, 163) + click(160, 163, 250)
LOAD_SLOT = 'DUNE37S1.SAV'


def original(path, sha, parser_error):
    if not path:
        parser_error('this case needs the original save')
    packed = path.read_bytes()
    if hashlib.sha256(packed).hexdigest() != sha:
        parser_error('unexpected original save: %s' % path)
    return packed, dune_save_patch.unpack(packed)


def journal_lines(log):
    """The words the book listed, in order, at its last opening."""
    listed, words = [], []
    for line in log.splitlines():
        if line.startswith('Book: journal '):
            words.append(int(line.split()[2].rstrip(','), 16))
        elif line.startswith('Book: ') and line.endswith(' line(s)'):
            listed, words = words, []
    return listed


def load_and_save(args, name, content, wrong, before=''):
    """Load content as Log 1, run `before`, open the book, save to Log 2."""
    script = NEW_GAME + LOAD + before + OPEN_BOOK + click(160, 195) + SAVE
    run = Run(args.engine, args.cd_data, args.out / name, script, [(LOAD_SLOT, content)])
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Saves: slot 0 loaded', 'Book: opened', 'Saves: DUNE37S2.SAV written'), wrong)
    return run


def check_save(args, wrong):
    packed, body = original(args.day_save, DAY_SAVE_SHA256, args.error)
    run = load_and_save(args, 'save', packed, wrong)
    path = run.out / 'saves' / SAVE_SLOT
    ours = dune_save_patch.unpack(path.read_bytes()) if path.is_file() else b''
    if len(ours) != BODY_BYTES:
        wrong.append('no save in the original layout')
        return
    cursor = struct.unpack_from('<H', body, len(body) - DATA_BYTES + CURSOR)[0]
    words = list(struct.unpack_from('<%dH' % ((cursor - 0xaa) // 2), body, JOURNAL))
    if journal_lines(run.log) != words:
        wrong.append('the book lists %s, the save holds %s' % (journal_lines(run.log), words))
    if ours[JOURNAL:DIALOGUE] != body[JOURNAL:DIALOGUE]:
        wrong.append('the journal block differs from the original save')
    if saved(run, [])[1] != cursor:
        wrong.append('cursor %#x, the original %#x' % (saved(run, [])[1], cursor))
    return "the original save's journal is shown and written back unchanged"


def check_older(args, wrong):
    packed, body = original(args.new_save, NEW_SAVE_SHA256, args.error)
    body = bytearray(body)
    body[JOURNAL:DIALOGUE] = bytes(JOURNAL_BYTES)
    struct.pack_into('<H', body, len(body) - DATA_BYTES + CURSOR, 0xaa)
    run = load_and_save(args, 'older', bytes(dune_save_patch.pack(body, packed)), wrong)
    words, cursor = saved(run, wrong)
    if journal_lines(run.log) != [0x8456, 0x8457]:
        wrong.append('the book lists %s' % journal_lines(run.log))
    if words[:3] != [0x8456, 0x8457, 0] or cursor != 0xae:
        wrong.append('saved %s cursor %#x' % (words[:3], cursor))
    return 'an older engine save keeps its lines and gets the journal'


def check_order(args, wrong):
    packed, body = original(args.new_save, NEW_SAVE_SHA256, args.error)
    leto, paragraph = DIALOGUE + LETO_LINE, DIALOGUE + NEXT_PARAGRAPH
    for name, action, topic, expected in (
            ('order', 12, 0x08, [0x8456, 0x8457, 0x8458, 0x0048]),
            ('mask', None, 0x10, [0x8456, 0x8457])):
        staged = bytearray(body)
        if action:
            staged[leto] = (staged[leto] & 0xf0) | action
            staged[paragraph + 1] = 0
            staged[paragraph + 2] &= 0x3f
        staged[leto + 2] = (staged[leto + 2] & 0xc3) | topic
        run = load_and_save(args, name, bytes(dune_save_patch.pack(staged, packed)), wrong,
                            before=LETO + click(160, 187))  # STOP TALKING
        words, cursor = saved(run, wrong)
        if words[:len(expected) + 1] != expected + [0] or cursor != 0xaa + 2 * len(expected):
            wrong.append('%s: saved %s cursor %#x' % (name, [hex(w) for w in words[:len(expected) + 1]], cursor))
    return "the trigger's line comes first, and a line without bits 0x0c is not recorded"


def check_record(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'record', NEW_GAME + OPEN_BOOK + click(160, 195) + LETO + SAVE)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Book: 2 line(s)', 'Dialogue: entry 290,', 'Dialogue: line recorded in the book'), wrong)
    cursor = saved(run, wrong)[1]
    if cursor != 0xb0:
        wrong.append('cursor %#x, the original 0xb0' % cursor)
    return 'only recorded lines, and the cursor moves as the original\'s'


def check_rows(args, wrong):
    script = NEW_GAME + OPEN_BOOK + PICTURE.format('cover') + click(160, 171) + click(160, 195) + PICTURE.format('closed')
    run = Run(args.engine, args.cd_data, args.out / 'rows', script)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    same(run, 'cover', COMMAND_BOX, COVER_COMMANDS_SHA256, "the cover's command box", wrong)
    in_order(run.log, ('Book: opened', 'Book: topic 1,', 'Book: closed'), wrong)
    return "the CD's rows, and Close book closes it"


def check_page(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'page', NEW_GAME + OPEN_BOOK + click(160, 171) + PICTURE.format('page'))
    if run.code:
        wrong.append('engine exit %d' % run.code)
    same(run, 'page', VIEW, PAGE_SHA256, 'the page', wrong)
    return "the first page is the original's"


def check_header(args, wrong):
    packed, _ = original(args.day_save, DAY_SAVE_SHA256, args.error)
    script = NEW_GAME + LOAD + OPEN_BOOK + click(*NEXT) * 3 + PICTURE.format('page')
    run = Run(args.engine, args.cd_data, args.out / 'header', script, [(LOAD_SLOT, packed)])
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Saves: slot 0 loaded', 'Book: page of line 3\n'), wrong)
    if not run.picture('page').is_file():
        wrong.append('no picture')
        return
    with Image.open(run.picture('page')) as image:
        picture = image.convert('RGB')

    def ink(x0, x1):
        return sum(sum(picture.getpixel((x, y))) < 60 for x in range(x0, x1) for y in range(55, 65))

    if not ink(100, 200):
        wrong.append('no first line where the page has one')
    elif ink(232, 280):
        wrong.append('the sentence runs on in the header\'s line')
    return "the speaker's header has its own line"


def check_letters(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'letters', NEW_GAME + OPEN_BOOK, extra='dune_language=6\n')
    if run.code:
        wrong.append('engine exit %d' % run.code)
    # "Paul Atreides llego a Dune": the accented o is the font's byte 0x0f.
    in_order(run.log, ('Book: journal 8457, entry 4446: "Paul Atreides lleg\x0f a Dune',), wrong)
    return 'the Spanish book keeps its accented letters'


def check_panel(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'panel', NEW_GAME + OPEN_BOOK + click(160, 171) + PICTURE.format('page'))
    if run.code:
        wrong.append('engine exit %d' % run.code)
    same(run, 'page', LEFT_BLOCK, LEFT_SHA256, 'the left block', wrong)
    same(run, 'page', COMPASS_BOX, COMPASS_SHA256, 'the compass box', wrong)
    return "the open book's panel is the original's"


NEXT, PREVIOUS, FRAME, STRIP = (53, 181), (32, 181), (275, 176), (20, 24)
# Points of the two halves that lie inside the panel's book record, which is off
# while the book is open, and one above the halves that closes the book.
NEXT_TOP, PREVIOUS_TOP, ABOVE_HALVES = (48, 166), (32, 170), (48, 158)


def check_turn(args, wrong):
    script = (NEW_GAME + OPEN_BOOK + click(*PREVIOUS) + click(*NEXT) + click(*NEXT_TOP) + click(*PREVIOUS_TOP)
              + click(*PREVIOUS) + PICTURE.format('cover') + click(*NEXT) + click(*NEXT_TOP)
              + click(*NEXT, wait=400) + click(*ABOVE_HALVES) + click(*NEXT_TOP) + click(*FRAME)
              + PICTURE.format('closed'))
    run = Run(args.engine, args.cd_data, args.out / 'turn', script)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Book: opened', 'Book: page of line 1\n', 'Book: page of line 2\n', 'Book: page of line 1\n',
                       'Book: back to the cover', 'Book: page of line 1\n', 'Book: page of line 2\n',
                       'Book: CREDITS.HNM played', 'Book: closed', 'Book: opened', 'Book: closed'), wrong)
    if run.log.count('Book: opened') != 2:
        wrong.append('the book was opened %d times, not twice' % run.log.count('Book: opened'))
    same(run, 'cover', VIEW, COVER_SHA256, 'the cover', wrong)
    return 'the clicks of the open book turn, keep the place and close'


def check_clip(args, wrong):
    script = NEW_GAME + OPEN_BOOK + click(160, 163) + click(*STRIP, wait=400) + PICTURE.format('page')
    run = Run(args.engine, args.cd_data, args.out / 'clip', script)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Book: page of line 1', 'Book: IRULAN.HNM played (result 0)'), wrong)
    same(run, 'page', VIEW, PAGE_SHA256, 'the page after the video', wrong)
    return "the strip plays the page's video"


def check_read(args, wrong):
    run = Run(args.engine, args.cd_data, args.out / 'read', NEW_GAME + OPEN_BOOK)
    if run.code:
        wrong.append('engine exit %d' % run.code)
    in_order(run.log, ('Book: journal 8456, entry 4442: "On Dune', 'Book: journal 8457, entry 4446: "Paul Atreides arrived'),
             wrong)
    return 'the journal words are read at base + 2 + 4 x index'


CASES = {'clip': check_clip, 'header': check_header, 'letters': check_letters, 'older': check_older, 'order': check_order, 'page': check_page,
         'panel': check_panel, 'read': check_read, 'record': check_record, 'rows': check_rows,
         'save': check_save, 'turn': check_turn}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('cases', nargs='*', choices=[[]] + sorted(CASES), help='default: all')
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--new-save', type=Path, help="the original's new-game DUNE37S0.SAV")
    parser.add_argument('--day-save', type=Path, help="the original's day-one DUNE37S3.SAV")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    args.error = parser.error
    args.engine = args.engine.resolve(strict=True)
    args.cd_data = args.cd_data.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    failed = 0
    for name in args.cases or sorted(CASES):
        wrong = []
        summary = CASES[name](args, wrong)
        if wrong:
            failed += 1
            print('FAIL %s: %s; artifacts: %s' % (name, '; '.join(wrong), args.out / name))
        else:
            print('PASS %s: %s' % (name, summary))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
