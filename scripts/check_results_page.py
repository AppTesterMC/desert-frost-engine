#!/usr/bin/env python3
"""Check the globe and its SEE RESULTS page (DOS floppy and CD).

The DOS programs put a yellow square in the globe screen's compass box and no
companion boxes beside the planet (records at floppy ds:2458, CD ds:1dc6).
SEE RESULTS (floppy CS:bcba-be24, CD bdbb-bed6) leaves a strip of each side
panel and keeps six figures and their arrows in the game data: floppy
ds:115c-116d, CD ds:115e-116f (FINDINGS "The SEE RESULTS page"). The engine
opens the page in a new game, saves, and the file's bytes are read.

The page's two titles and the words the map writes itself are the chosen
language's COMMAND strings (floppy CS:bcf9-bd13 and bea6-bee1, CD bdfa-be1a
and bfa7-bfe2). For every language of each release a patched log is loaded,
which opens the page, and the map's density window and (floppy) a troop's
popup are opened; the text is read from the engine's log and compared with the strings
of the player's own files. No game data is kept.
"""
import argparse
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

from PIL import Image

import dune_save_patch
import dune_sprite_sheet

# Save prefix, data segment length, SAVE GAME row, offset of the figures.
RELEASES = {'floppy': ('DUNE21S', 4718, 179, 0x115c), 'cd': ('DUNE37S', 4705, 187, 0x115e)}
# Harkonnen and Atreides of the controlled areas, spice and men, as the page takes them.
FIGURES = (0xa4, 0xa2, 0xa8, 0xa6, 0xac, 0xaa)
# The globe's LOAD GAME row, the contact range's word.
LOAD_ROW = {'floppy': 187, 'cd': 179}
CONTACT = {'floppy': 0x1174, 'cd': 0x1176}
LANGUAGES = {'floppy': 3, 'cd': 7}
# COMMAND strings, counted from 1.
STRINGS = {
    'floppy': {'day': 0xb6, 'charisma': 0xb7, 'no troops': 0x5c, 'none': 0x5f, 'density': 0x5b,
               'occupation': 0x5e, 'equipment': 0x64, 'troop': 0x32},
    'cd': {'day': 0xc2, 'charisma': 0xc3, 'no troops': 0x66, 'none': 0x69, 'density': 0x65,
           'occupation': 0x68, 'equipment': 0x6e, 'troop': 0x3c},
}
# The two characters after the day: the programs' table (floppy ds:2a36, CD
# ds:251a), four endings a language. A byte from 0x80 on is printed as '@'.
ENGLISH, POINT, RING = ('th', 'st', 'nd', 'rd'), ('. ',) * 4, ('\x14 ',) * 4
ENDINGS = {
    'floppy': (ENGLISH, ('@ ', 'er', '@ ', '@ '), POINT),
    'cd': (ENGLISH, ('} ', 'er', '} ', '} '), POINT, ENGLISH, RING, RING, RING),
}


def click(x, y):
    return 'click left %d %d\nwait 600\n' % (x, y)


def run(engine, data, out, script, release, language=1, seeds=()):
    (out / 'saves').mkdir(parents=True)
    (out / 'frames').mkdir()
    for name, packed in seeds:
        (out / 'saves' / name).write_bytes(packed)
    (out / 'input.script').write_text('wait 1000\n' + script + 'quit\n')
    config = ('[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\n'
              'dune_no_music=1\ndune_language=%d\ndune_rng_seed=1\n') % (
                  out / 'saves', out / 'input.script', out / 'frames', language)
    config += 'dune_skip_cd_story=1\n' if release == 'cd' else 'dune_floppy_start=99\ndune_intro_start=99\n'
    (out / 'game.ini').write_text(config)
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    with (out / 'stdout.log').open('w') as stream:
        subprocess.run([str(engine), '-c', str(out / 'game.ini'), '--gfx-mode=surface', '--no-fullscreen',
                        '--path=' + str(data), 'dune'], cwd=out, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, timeout=180)
    for audio in out.rglob('audio.raw'):
        audio.unlink()


def check_release(engine, data, out, release):
    prefix, size, save_row, previous = RELEASES[release]
    # SEE DUNE MAP, the planet button, SEE RESULTS, SAVE GAME, log 1.
    run(engine, data, out,
        click(160, 163) + click(35, 176) + 'checkpoint globe\n' + click(160, 171) + 'wait 1500\n'
        + 'checkpoint results\n' + click(160, save_row) + click(160, 163), release)
    saved = out / 'saves' / (prefix + '1.SAV')
    frames = [out / 'frames' / name for name in ('globe.png', 'results.png')]
    if not saved.is_file() or not all(f.is_file() for f in frames):
        return ['the engine did not open the page and save (see %s)' % out]
    failures = []
    globe, results = (Image.open(f).convert('RGB') for f in frames)
    r, g, b = globe.getpixel((275, 177))
    if not (r > 200 and g > 200 and b < 150):
        failures.append('the compass box of the globe has no yellow square (see %s)' % out)
    # The side panels rest 96 pixels out: their inner edge stays at x 0 to 5
    # and 314 to 319, beside the plain ground of the page.
    for left in (0, 314):
        if len(results.crop((left, 20, left + 6, 140)).getcolors(1024)) < 3:
            failures.append('no strip of the side panel at x %d on the results page (see %s)' % (left, out))
    body = dune_save_patch.unpack(saved.read_bytes())
    segment = body[len(body) - size:]
    word = lambda offset: struct.unpack_from('<H', segment, offset)[0]
    values = [word(offset) for offset in FIGURES]
    kept = [word(previous + 2 * i) for i in range(6)]
    if not all(values[0::2]) or kept != values:
        failures.append('the page kept %s for the figures %s (see %s)' % (kept, values, out))
    # A new game: up for each Harkonnen figure, level for each Atreides one.
    arrows = list(segment[previous + 12:previous + 18])
    if arrows != [1, 3, 1, 3, 1, 3]:
        failures.append('the arrows are %s, not [1, 3, 1, 3, 1, 3] (see %s)' % (arrows, out))
    return failures + check_words(engine, data, out, release, body, len(body) - size, saved.read_bytes())


def commands(data, release, language):
    """COMMAND<language>.HSQ of the player's files, each string without its end mark."""
    name = 'COMMAND%d.HSQ' % language
    packed = (dune_sprite_sheet.dat(data / 'DUNE.DAT').get(name) if release == 'cd'
              else (data / name).read_bytes())
    bank = dune_sprite_sheet.unhsq(packed)
    return [bank[start:bank.index(b'\xff', start)].decode('latin-1')
            for start in struct.unpack_from('<%dH' % (struct.unpack_from('<H', bank)[0] // 2), bank)]


def written(text, value):
    """The number written over the first one of the text (floppy CS:dde7): three
    characters that end where it ends. Returns the text and that place."""
    end = 0
    while not text[end].isdigit():
        end += 1
    while end < len(text) and text[end].isdigit():
        end += 1
    return text[:end - 3] + '%3d' % value + text[end:], end


def titles(bank, release, language, day, charisma):
    """The page's two titles as the original composes them."""
    ids = STRINGS[release]
    first, end = written(bank[ids['day'] - 1], day)
    tens, units = first[end - 2], int(first[end - 1])
    entry = units if tens != '1' and units < 4 else 0
    if language == 2 and entry == 1 and tens != ' ':
        entry = 0  # the French "er" is the first day's alone
    first = first[:end] + ENDINGS[release][language - 1][entry] + first[end + 2:]
    first = ''.join('@' if ord(c) >= 0x80 else c for c in first)
    return first, written(bank[ids['charisma'] - 1], charisma)[0]


def check_words(engine, data, out, release, body, base, packed):
    """The titles and the map's words in every language."""
    prefix = RELEASES[release][0]
    ids = STRINGS[release]
    failures = []
    for language in range(1, LANGUAGES[release] + 1):
        bank = commands(data, release, language)
        # The second day in every language; in English and French also the
        # first, a teen and a day that ends in one.
        for day in (2, 1, 11, 21) if language <= 2 else (2,):
            copy = bytearray(body)
            struct.pack_into('<H', copy, base + 0x02, (day - 1) * 16)
            copy[base + 0x29] = 84  # charisma 42
            copy[base + 0x04] = copy[base + 0x0b] = 1
            copy[base + 0x2a] = 5  # SEE SPICE DENSITY is open
            # The sietch beside the palace and its troop, hired and in reach.
            copy[base + 0x100 + 11 * 28 + 10] = (copy[base + 0x100 + 11 * 28 + 10] & 0x7f) | 0x10
            copy[base + 0x8aa + 2 * 27 + 3] &= 0x7f
            struct.pack_into('<H', copy, base + CONTACT[release], 0xff)
            script = (click(160, 163) + click(35, 176) + click(160, LOAD_ROW[release]) + click(160, 163)
                      + 'checkpoint results\n' + click(160, 163))
            if day == 2:
                # The floppy troop's popup (the CD program's figures are not on
                # the engine's flat map, so none opens there); then the density
                # window, a sietch without a troop under the pointer, and the
                # footer's other map.
                script += ('click right 236 89\nwait 800\ncheckpoint popup\nclick right 236 89\nwait 800\n'
                           + click(160, 179) + 'move 180 52\nwait 600\nmove 180 80\nwait 600\ncheckpoint hover\n'
                           + 'move 300 10\n' + click(160, 115) + 'checkpoint occupation\n')
            away = out / ('language-%d-day-%d' % (language, day))
            run(engine, data, away, script, release, language,
                ((prefix + '1.SAV', bytes(dune_save_patch.pack(copy, packed))),))
            log = away / 'saves' / 'dune-ios.log'
            text = log.read_text(encoding='latin-1') if log.is_file() else ''
            wanted = 'Results: %s | %s\n' % titles(bank, release, language, day, 42)
            if wanted not in text:
                shown = [line for line in text.split('\n') if line.startswith('Results:')]
                failures.append('language %d day %d: the titles are not %r but %r (see %s)'
                                % (language, day, wanted, shown[-1:], away))
            if day != 2:
                continue
            popup = release == 'floppy'
            for key in ('density', 'no troops', 'occupation') + (('equipment', 'none') if popup else ()):
                if 'Map word: %s\n' % bank[ids[key] - 1] not in text:
                    failures.append('language %d: the map did not write %r, its "%s" (see %s)'
                                    % (language, bank[ids[key] - 1], key, away))
            # The words between the men and the motivation of the popup's string.
            form = bank[ids['troop'] - 1]
            between = form[form.index('<0') + 2:form.index('\x91', form.index('<0'))]
            if popup and not re.search('Map word: [0-9]+' + re.escape(between) + '[0-9]+%\n', text):
                failures.append('language %d: the popup has no "men%r" (see %s)' % (language, between, away))
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True, help='the engine binary')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy folder')
    parser.add_argument('--cd-data', type=Path, help='the CD folder (DNCDPRG.EXE, DUNE.DAT)')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    releases = [('floppy', args.game_data)] + ([('cd', args.cd_data)] if args.cd_data else [])
    failures = []
    for release, data in releases:
        failures += ['%s: %s' % (release, f)
                     for f in check_release(engine, data.resolve(strict=True), out / release, release)]
    for failure in failures:
        print('FAIL results page:', failure)
    if failures:
        return 1
    print('PASS results page: %s (evidence: %s)' % (', '.join(r for r, _ in releases), out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
