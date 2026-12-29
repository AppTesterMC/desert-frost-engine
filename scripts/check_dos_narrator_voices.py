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
               with the generic numbers, a still face, a click ends the dream
               and the voice
  dream-text   the same dream in the three text modes: the strip at the foot in
               mode 0, the balloon in mode 1, no text in mode 2
  dream-asleep the game stopped for 17 s in the middle of a dream (a phone put
               aside): the dream and its line are still there afterwards
  game-over    the Water of Life's ending (CD): the caption's voice with the
               take none, WHAT ? says it again with B and stops the first; it is
               heard to its end, and RESTART and LOAD GAME stop it before
               DEAD2.HNM (the load uses an original CD save, DUNE_CD_SAVE)
  comm         the COMM room: VIEW NEW MESSAGES, the narrator, a message from the
               Emperor (his narrator line, the wait, his line with his mouth), a
               click stops it
  comm-cancel  VIEW NEW MESSAGES and then Cancel (PZ029)
  shipment     the shipment's narrator (PZ027I) before the departure
  worm         CALL A WORM (PZ2BC), a click on a place (its name), the ride waits

The game files are the user's own; nothing of them is stored.
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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
    # ds:EA holds the message's id here, and then 9908 starts no animation and
    # 9de3 draws no mouth (9936, 9e39).
    check(spoken >= 0 and not any(l.startswith('Mouth') for l in text.splitlines()), "the dream's face is still")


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


def case_dream_asleep(engine, out, data):
    """A dream on a phone that is put aside: its 15 s are time the game ran.

    The engine is stopped (SIGSTOP) for 17 s two seconds into the dream, as an
    app in the background is, and then goes on. The dream must still be there:
    its words are heard only, or read only, while it lasts.
    """
    out = Path(out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    (out / 'saves').mkdir(parents=True)
    (out / 'input.script').write_text('wait 45000\nquit\n')
    lines = ['[scummvm]', 'savepath=%s' % (out / 'saves'), 'dune_input=%s' % (out / 'input.script'),
             'dune_rng_seed=1', 'dune_no_music=1'] + dream_config(2)
    (out / 'engine.ini').write_text(''.join(line + '\n' for line in lines))
    path = out / 'saves' / 'dune-ios.log'

    def log():
        return path.read_text(errors='replace') if path.exists() else ''

    with open(out / 'stdout.log', 'w') as stream:
        game = subprocess.Popen([str(Path(engine).resolve()), '-c', str(out / 'engine.ini'), '--gfx-mode=surface',
                                 '--no-fullscreen', '--path=%s' % (data or harness.data_dir('cd')), 'dune'],
                                cwd=Path(engine).resolve().parent,
                                env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy'),
                                stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.time() + 40
            while time.time() < deadline and 'Vision: CD dream entry ends' not in log() and game.poll() is None:
                time.sleep(0.2)
            time.sleep(2)
            game.send_signal(signal.SIGSTOP)
            time.sleep(17)
            game.send_signal(signal.SIGCONT)
            time.sleep(3)
            resumed = log()
            game.wait(timeout=60)
        finally:
            if game.poll() is None:
                game.send_signal(signal.SIGCONT)
                game.kill()
                game.wait()
    check('Vision: CD dream entry ends' in resumed and 'Vision: the dream ends' not in resumed,
          'a dream put aside for 17 s goes on afterwards')
    final = log()
    check('Vision: the dream ends, back to the room' in final and 'Voice: stopped (talk over)' not in final,
          'and ends by itself with its line heard to the end',
          ' | '.join(l for l in final.splitlines() if l.startswith(('Voice:', 'Vision:')))[-200:])


def case_game_over(engine, out, data):
    # Water of Life (ending 3): Stilgar says the caption (PF, folder F). WHAT ? says it
    # again with the other take; the first call has none, the second B.
    script = ['wait 15000', 'checkpoint plate', 'click left 160 187', 'wait 1500', 'checkpoint what',
              'wait 18000', 'quit']
    config = ['dune_cd_voice_mode=2', 'dune_story_setup=water-of-life', 'dune_real_time=true',
              'dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']
    log, _ = harness.run(engine, out, 'cd', script, config, seconds=200)
    shown = index_of(log, 'Ending: DEAD.HNM shown')
    voices = [l for l in log.splitlines()[shown:] if l.startswith(('Voice', 'Ending: WHAT'))] if shown >= 0 else []
    names = [l for l in voices if l.startswith('Voice: PF\\PF')]
    check(len(names) >= 2 and names[0].startswith('Voice: PF\\PFFFFI.VOC,') and names[1].startswith('Voice: PF\\PFFFFIB.VOC,'),
          'the caption is said as PFFFF and then, by WHAT ?, PFFFFIB', ' | '.join(names[:3]) or 'no voice')
    check(len(voices) > 1 and voices[-1] == 'Voice: over', 'the caption is heard to its end on the game over',
          voices[-1] if voices else 'no voice')
    what = index_of('\n'.join(voices), 'Ending: WHAT ?')
    stopped = index_of('\n'.join(voices), 'Voice: stopped (WHAT ?)')
    check(what >= 0 and stopped > what and names[:2] and not any(l.startswith('Voice: over') for l in voices[:what]),
          'WHAT ? stops the caption in the middle', 'WHAT ? line %d, stop line %d' % (what, stopped))

    # The way out in the middle of the caption: RESTART GAME, then LOAD GAME and
    # its first log.
    script = ['wait 15000', 'click left 160 187', 'wait 500', 'click left 160 163', 'wait 4000', 'quit']
    log, _ = harness.run(engine, out / 'restart', 'cd', script, config, seconds=200)
    left = index_of(log, 'Voice: stopped (game over left)')
    check(left >= 0 and index_of(log, 'Ending: DEAD2.HNM', left) > left and
          index_of(log, 'Voice: P', left) < 0, 'RESTART GAME stops the caption before DEAD2.HNM', 'line %d' % left)
    save = Path(os.environ.get('DUNE_CD_SAVE', harness.captures().parent / 'C/DUNECD/DUNE37S0.SAV'))
    with tempfile.TemporaryDirectory() as saves:
        shutil.copy(save, Path(saves) / save.name.replace('S0.', 'S1.'))
        script = ['wait 15000', 'click left 160 187', 'wait 500', 'click left 160 171', 'wait 500',
                  'click left 160 163', 'wait 6000', 'quit']
        log, _ = harness.run(engine, out / 'load', 'cd', script, config, saves=saves, seconds=200)
    left = index_of(log, 'Voice: stopped (game over left)')
    check(left >= 0 and index_of(log, 'Saves: slot 0 loaded', left) > left and
          index_of(log, 'Voice: over', left) < 0, 'LOAD GAME stops the caption', 'line %d' % left)

def comm_config():
    return ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1', 'dune_real_time=true',
            'dune_room_scans=1', 'dune_scene_scripts=1', 'dune_story_setup=comm', 'dune_cd_voice_mode=1']


def comm_entry_name(log, sender_letter_base):
    """The Emperor's line of the COMM message: n = its 1-based sentence - base (cfb9, 155 for group 11)."""
    m = re.search(r'Dialogue: entry \d+, condition \d+, sentence (\d+), ', log[log.rfind('COMM: message from person'):])
    if not m:
        return ''
    n = int(m.group(1)) + 1 - sender_letter_base
    return 'PL\\PL%03XI.VOC' % n


def case_comm(engine, out, data):
    # VIEW NEW MESSAGES (PZ02A), the Emperor's row (PZ025: 0x1a + sender 11), the wait
    # for the narrator, the Emperor's line (PL, his folder, base 155), a click on the
    # view ends it.
    # The pick takes about 5 s to the line's first sound (the narrator, the
    # console's frames under him, then the face), and the line lasts 3 s: the
    # click is inside it.
    script = ['wait 4000', 'checkpoint room', 'click left 160 171', 'wait 6000', 'checkpoint list',
              'click left 160 163', 'wait 6200', 'checkpoint message', 'click left 20 20', 'wait 3000',
              'checkpoint after',
              # Messages already seen (row 3), and the Emperor's row again.
              'click left 160 179', 'wait 5000', 'click left 160 163', 'wait 6000', 'quit']
    log, _ = harness.run(engine, out, 'cd', script, comm_config(), seconds=200)
    voices = [l for l in log.splitlines() if l.startswith(('Voice', 'COMM: message', 'COMM: sender'))]
    names = [l.split(' ', 1)[1].split(',')[0] for l in voices if l.startswith('Voice: P')]
    wanted = ['PZ\\PZ02AI.VOC', 'PZ\\PZ025I.VOC', comm_entry_name(log, 155)]
    check(names[:3] == wanted, 'VIEW NEW, the Emperor and his line come in this order',
          ' | '.join(names[:4]) or 'no voice')
    order = [i for i, l in enumerate(log.splitlines()) if l.startswith(('Voice: PZ\\PZ025I', 'COMM: sender 11', 'Voice: PL'))]
    check(len(order) >= 3 and order[0] < order[1] < order[2],
          'the narrator is heard before the sender appears and before his line', str(order))
    # CD 2806 (signal frames, then aba9 at 2814) and 28a1 (connection frames, then aba9
    # at 28aa): the frames run while the narrator speaks, and what follows waits for him.
    for voice, frames, then, what in (('Voice: PZ\\PZ02A', 'COMM: incoming signal', 'Room rows: [EMPEROR',
                                       'the list waits for'),
                                      ('Voice: PZ\\PZ025I', 'COMM: connecting', 'COMM: sender 11',
                                       'the face waits for')):
        said = index_of(log, voice)
        at = [said, index_of(log, frames, max(said, 0)), index_of(log, 'Voice: over', max(said, 0)),
              index_of(log, then, max(said, 0))]
        check(said >= 0 and said < at[1] < at[2] < at[3],
              'the narrator speaks over the frames, and %s him' % what, str(at))
    stop = index_of(log, 'Voice: stopped (talk over)')
    check(stop >= 0 and index_of(log, 'Voice: PL') < stop,
          'a click on the view stops the Emperor\'s line', 'stop line %d' % stop)
    check(index_of(log, 'Mouth: portrait 11,', index_of(log, 'COMM: sender 11')) >= 0,
          "the Emperor's mouth moves in the console's talk")
    # CD 29b5 -> 28e1 (2902) puts ds:47a9 back to 0, so the same sender is announced again.
    picked = [l for l in log.splitlines() if l.startswith('COMM: message from person 11,')]
    announced = [l for l in log.splitlines() if l.startswith('Voice: PZ\\PZ025I.VOC')]
    check(len(picked) == 2 and len(announced) == 2, 'the same sender is announced again after the receiver has closed',
          '%d message(s), %d announcement(s)' % (len(picked), len(announced)))


def case_comm_cancel(engine, out, data):
    script = ['wait 4000', 'checkpoint room', 'click left 160 171', 'wait 6000', 'checkpoint list',
              'click left 160 171', 'wait 3000', 'checkpoint after', 'quit']
    log, _ = harness.run(engine, out, 'cd', script, comm_config(), seconds=200)
    names = [l.split(' ', 1)[1].split(',')[0] for l in log.splitlines() if l.startswith('Voice: PZ')]
    check(names[:2] == ['PZ\\PZ02AI.VOC', 'PZ\\PZ029I.VOC'], 'Cancel says PZ029 after VIEW NEW',
          ' | '.join(names[:3]) or 'no voice')


def case_shipment(engine, out, data):
    # The shipment journey (CD 261c): PZ027I after the stars, before the departure's
    # sound and poses. Nothing is clicked in the journey itself.
    script = ['wait 3000', 'click left 275 189', 'wait 3000', 'click left 275 164', 'wait 16000',
              'checkpoint arrived', 'quit']
    config = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1', 'dune_real_time=true',
              'dune_story_setup=shipment', 'dune_cd_voice_mode=1']
    log, _ = harness.run(engine, out, 'cd', script, config, seconds=200)
    lines = log.splitlines()
    said = index_of(log, 'Voice: PZ\\PZ027I.VOC,')
    departure = index_of(log, 'Shipment: departure, ')
    check(said >= 0 and (departure < 0 or said < departure),
          'the shipment says PZ027I before the departure', 'line %d, departure %d' % (said, departure))
    check(said >= 0 and index_of(log, 'Voice: over', said) >= 0,
          'the narrator is heard to its end', lines[said] if said >= 0 else 'no voice')


def case_worm(engine, out, data):
    # CALL A WORM (CD 4340): PZ2BC as the window opens; a click on Carthag-Timin (place 11,
    # name 0x2bc + ((1 << 4) | 4) = 0x2d0) cuts it, says PZ2D0, and the ride waits for it.
    script = ['wait 4000', 'click left 160 171', 'wait 3000', 'click left 176 86', 'wait 9000',
              'checkpoint after', 'quit']
    config = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1', 'dune_real_time=true',
              'dune_story_setup=voice-worm', 'dune_cd_voice_mode=1']
    log, _ = harness.run(engine, out, 'cd', script, config, seconds=200)
    names = [l.split(' ', 1)[1].split(',')[0] for l in log.splitlines() if l.startswith('Voice: PZ')]
    check(names[:2] == ['PZ\\PZ2BCI.VOC', 'PZ\\PZ2D0I.VOC'], 'the worm window says PZ2BC, then the place PZ2D0',
          ' | '.join(names[:3]) or 'no voice')
    cut = index_of(log, 'Voice: stopped (another voice)')
    picked = index_of(log, 'Worm map: destination place 11')
    check(cut >= 0 and picked > cut, 'a click on the place cuts PZ2BC and the ride waits for PZ2D0',
          'cut %d, destination %d' % (cut, picked))


CASES = {'dream': case_dream, 'dream-text': case_dream_text, 'dream-asleep': case_dream_asleep,
         'game-over': case_game_over,
         'comm': case_comm, 'comm-cancel': case_comm_cancel, 'shipment': case_shipment,
         'worm': case_worm}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', default=None, help='the CD folder (default: the harness folder)')
    parser.add_argument('--only', nargs='*', default=None)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = Path(args.data) if args.data else None
    for name in (args.only or CASES):
        CASES[name](args.engine, out / name, data)
    print('%d check(s) failed' % len(FAILED) if FAILED else 'all narrator voice checks passed')
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
