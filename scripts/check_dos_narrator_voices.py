#!/usr/bin/env python3
"""check_dos_narrator_voices.py ENGINE OUTPUT [--data CD_FOLDER] [--only CASE ...]

The DOS CD speaks in more places than the talks: a dream, a message from far
away, the game over, the COMM room, the shipment, the worm's destination, the
prologue's cards and the intro. Each case runs the engine headless with
dune_cd_voice_mode set (so that voices sound, see voices.h) and checks the
log: the names come in the right order, a click in the middle stops the
voice, the end of the scene stops it, and a scene without a recording goes
on. Names are computed here from DIALOGUE, not copied from the engine.

Cases:
  dream        the harvester-loss dream (group 16, list 4): the sender's voice
               with the generic numbers, a click ends the dream and the voice
  dream-text   the same dream in the three text modes: the strip at the foot in
               mode 0, the balloon in mode 1, no text in mode 2
  game-over    the Water of Life's ending (CD): the caption's voice with the
               take none, WHAT ? says it again with B and stops the first

The game files are the user's own; nothing of them is stored.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness  # noqa: E402

FAILED = []


def check(ok, name, detail=''):
    print('%s narrator voices: %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok or not detail else ' (%s)' % detail),
          flush=True)
    if not ok:
        FAILED.append(name)


def voice_lines(log):
    return [l for l in log.splitlines() if l.startswith('Voice')]


def index_of(log, prefix, start=0):
    lines = log.splitlines()
    for i in range(start, len(lines)):
        if lines[i].startswith(prefix):
            return i
    return -1


def generic_name(sentence, speaker):
    """A group 16 line (ds:47dc): n = number + 562, the speaker's folder, the outside letter (cd 2c4a, a8bc)."""
    n = sentence + 1 + 999 - 437
    letter = chr(ord('A') + min(speaker, 14))
    return 'P%s\\P%s%03X%s.VOC' % (letter, letter, n, 'O')


def dream_sentence(log, start):
    """The sentence of the first line said after the dream began (its Dialogue line)."""
    for line in log.splitlines()[start:]:
        m = re.match(r'Dialogue: entry \d+, condition \d+, sentence (\d+), ', line)
        if m:
            return int(m.group(1))
    return -1


def case_dream(engine, out, data):
    script = ['wait 3000', 'checkpoint dream', 'wait 2000', 'click left 160 60', 'wait 2000',
              'checkpoint after', 'quit']
    log, _ = harness.run(engine, out / 'dream', 'cd', script, dream_config(1), seconds=120)
    text = log
    start = index_of(text, 'Vision: CD dream entry ends')
    spoken = index_of(text, 'Voice: P', start if start >= 0 else 0)
    voice = text.splitlines()[spoken] if spoken >= 0 else ''
    sentence = dream_sentence(text, max(0, index_of(text, 'Vision: the dream,')))
    expected = generic_name(sentence, 14)  # the sender 0x0f is a Fremen: folder O
    check(sentence >= 0 and voice.startswith('Voice: %s,' % expected),
          'the dream says its line first, as %s' % expected, voice or 'no voice line')
    tap = index_of(text, 'Tap: the dream ends early')
    stopped = index_of(text, 'Voice: stopped (talk over)')
    check(spoken >= 0 and tap > spoken and stopped > tap,
          'a click ends the dream and stops its voice', 'tap %d, stop %d' % (tap, stopped))
    after = text.splitlines()[tap:] if tap >= 0 else []
    check(tap >= 0 and not any(l.startswith('Voice: over') for l in after),
          'nothing goes on after the click', 'the voice was cut, not finished')


def case_dream_text(engine, out, data):
    pictures = {}
    for mode in (0, 1, 2):
        script = ['wait 3000', 'checkpoint dream', 'wait 2000', 'quit']
        log, frames = harness.run(engine, out / ('dream-mode%d' % mode), 'cd', script, dream_config(mode),
                                  seconds=120)
        check(index_of(log, 'Voice: P') >= 0, 'the dream speaks in text mode %d' % mode)
        pictures[mode] = frames / 'dream.png'
    try:
        from PIL import Image
    except ImportError:
        check(False, 'the dream text pictures', 'PIL is needed')
        return
    # 8d62: mode 0 is the strip at the foot (223C), mode 1 the balloon (2224), mode 2 neither.
    # White pixels at the foot, the balloon's blue in its place.
    light = {}
    for mode, path in pictures.items():
        if not path.exists():
            check(False, 'a picture in text mode %d' % mode, str(path))
            return
        pixels = Image.open(path).convert('RGB').load()
        def count(box, colour=None):
            x0, y0, x1, y1 = box
            if colour is None:
                return sum(1 for x in range(x0, x1) for y in range(y0, y1) if min(pixels[x, y]) > 235)
            return sum(1 for x in range(x0, x1) for y in range(y0, y1)
                       if all(abs(pixels[x, y][i] - colour[i]) < 16 for i in range(3)))
        # The balloon is one blue (68, 84, 200) of the dream's palette; the words are white.
        light[mode] = (count((0, 120, 320, 148)), count((150, 15, 310, 100), (68, 84, 200)))
    check(light[0][0] > 40 and light[0][1] < 20, 'mode 0 shows the strip at the foot', 'strip, balloon %r' % (light,))
    check(light[1][1] > 40 and light[1][0] < 20, 'mode 1 shows the balloon', 'strip, balloon %r' % (light,))
    check(light[2][0] < 20 and light[2][1] < 20, 'mode 2 shows no text', 'strip, balloon %r' % (light,))


def dream_config(mode):
    return ['dune_cd_voice_mode=%d' % mode, 'dune_story_setup=voice-dream', 'dune_real_time=true',
            'dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']


def case_game_over(engine, out, data):
    # Water of Life (ending 3): Stilgar says the caption (PF, folder F). WHAT ? says it
    # again with the other take; the first call has none, the second B.
    script = ['wait 15000', 'checkpoint plate', 'click left 160 187', 'wait 1500', 'checkpoint what', 'quit']
    config = ['dune_cd_voice_mode=2', 'dune_story_setup=water-of-life', 'dune_real_time=true',
              'dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']
    log, _ = harness.run(engine, out, 'cd', script, config, seconds=200)
    shown = index_of(log, 'Ending: DEAD.HNM shown')
    voices = [l for l in log.splitlines()[shown:] if l.startswith(('Voice', 'Ending: WHAT'))] if shown >= 0 else []
    names = [l for l in voices if l.startswith('Voice: PF\\PF')]
    check(len(names) >= 2 and names[0].startswith('Voice: PF\\PFFFFI.VOC,') and names[1].startswith('Voice: PF\\PFFFFIB.VOC,'),
          'the caption is said as PFFFF and then, by WHAT ?, PFFFFIB', ' | '.join(names[:3]) or 'no voice')
    what = index_of('\n'.join(voices), 'Ending: WHAT ?')
    stopped = index_of('\n'.join(voices), 'Voice: stopped (WHAT ?)')
    check(what >= 0 and stopped > what and names[:2] and not any(l.startswith('Voice: over') for l in voices[:what]),
          'WHAT ? stops the caption in the middle', 'WHAT ? line %d, stop line %d' % (what, stopped))

CASES = {'dream': case_dream, 'dream-text': case_dream_text, 'game-over': case_game_over}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', default=None, help='the CD folder (default: the harness folder)')
    parser.add_argument('--only', nargs='*', default=None)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    data = Path(args.data) if args.data else None
    for name in (args.only or CASES):
        CASES[name](args.engine, out / name, data)
    print('%d check(s) failed' % len(FAILED) if FAILED else 'all narrator voice checks passed')
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
