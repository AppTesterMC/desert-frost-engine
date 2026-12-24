#!/usr/bin/env python3
"""Check that a nine-line page is one balloon, as the original shows it.

Leto's first speech is replaced by nine lines in a temporary copy of the floppy
data, then the first click must display every line: the original's balloon
code (CS:9947-99ab) takes the tallest balloon with no vertical margins when no
balloon holds the page and draws all of it (FINDINGS "The words in a floppy
balloon"). The second click ends the talk. The text is found with the
original's font. No save is needed: the page is one written in the test.
"""

import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from PIL import Image

from dune_sprite_sheet import unhsq

SPEECH = (b'APPROACH NORTH\rFOLLOW THE GUIDE\rOBSERVE THE SIGNS\rWALK OVER THE DUNE\r'
          b'RETURN TO THE SIEGE\rWAIT FOR A SHIPMENT\rDRAW THE NEXT MAP\rWATCH THE ARRIVAL\r'
          b'ORBITAL SIGNAL')


def phrases(path):
    bank = unhsq(path.read_bytes())
    count = struct.unpack_from('<H', bank)[0] // 2
    return [bytes(bank[offset:bank.index(b'\xff', offset)]) for offset in struct.unpack_from(f'<{count}H', bank)]


def prepare_data(source, target, speech=SPEECH):
    # Replace only Leto's first speech in a temporary phrase bank. The original
    # room, speaker, font, chapter, buttons and dialogue history remain active.
    entries = phrases(source / 'PHRASE11.HSQ')
    if entries[0] != b"I'm the Duke Leto Atreides, your father.":
        raise ValueError('This test requires the English DOS floppy release')
    entries[0] = speech
    offset = len(entries) * 2
    table = bytearray()
    for entry in entries:
        table.extend(struct.pack('<H', offset))
        offset += len(entry) + 1
    target.mkdir()
    (target / 'PHRASE11.HSQ').write_bytes(table + b'\xff'.join(entries) + b'\xff')
    for p in source.iterdir():
        if p.is_file() and p.name.upper() != 'PHRASE11.HSQ':
            (target / p.name).symlink_to(p)


def displays_word(image, font, word):
    ink = set()
    width = 0
    for char in word.encode('ascii'):
        glyph = font[256 + 9 * char:256 + 9 * (char + 1)]
        for row, bits in enumerate(glyph):
            for column in range(8):
                if bits & (0x80 >> column):
                    ink.add((width + column, row))
        width += font[char]
    glyph_area = [(x, y, (x, y) in ink) for y in range(9) for x in range(width)]
    pixels = image.load()
    # Both the former black ink and Leto's dark palette ink contrast with the blue tile.
    return any(all((max(pixels[x + dx, y + dy]) < 64) == expected
                   for dx, dy, expected in glyph_area)
               for y in range(8, 105 - 8) for x in range(124, 312 - width + 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('floppy_data', type=Path)
    args = parser.parse_args()
    source = args.floppy_data.resolve(strict=True)
    font = unhsq((source / 'DUNECHAR.HSQ').read_bytes())
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        prepare_data(source, work / 'data')
        for folder in ('saves', 'frames'):
            (work / folder).mkdir()
        (work / 'input.script').write_text(
            'wait 3000\nmove 160 171\nclick left 160 171\nwait 800\ncheckpoint first\n'
            'click left 160 80\nwait 800\ncheckpoint second\nquit\n')
        config = work / 'scummvm.ini'
        config.write_text('[scummvm]\ndune_floppy_start=99\ndune_intro_start=99\n'
                          'dune_rng_seed=1\ndune_no_music=1\n'
                          f'dune_checkpoint_dir={work / "frames"}\nsavepath={work / "saves"}\n'
                          f'dune_input={work / "input.script"}\n')
        subprocess.run([args.binary.resolve(strict=True), '-c', config, '--no-fullscreen',
                        '--gfx-mode=surface', '--path=' + str(work / 'data'), 'dune'],
                       cwd=work, env=dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy'),
                       check=True, timeout=90)
        # The last line's first letters stand under the speaker's portrait, so it is found by its end.
        words = ('APPROACH', 'SIGNAL')
        for page, expected in [('first', words), ('second', ())]:
            with Image.open(work / 'frames' / (page + '.png')) as frame:
                visible = tuple(word for word in words if displays_word(frame.convert('RGB'), font, word))
            if visible != expected:
                raise SystemExit(f'FAIL on {page} click: expected {expected}, displayed {visible}')
    print('PASS: the first click displays the first and the last line of the page in one balloon.')


if __name__ == '__main__':
    main()
