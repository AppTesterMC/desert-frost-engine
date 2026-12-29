#!/usr/bin/env python3
"""Check the DOS CD's Mixer Panel by scripted taps in the throne room.

Every run starts a new game (intro skipped) on the CD data and writes its own
scummvm.ini. A scripted run has dune_cd_voice_mode=player, so it has the voices
and the text mode a player with those settings gets. The panel's picture is compared with the original CD program's
(captures/cd-explore, explore-16, recorded with No Subtitles); everything else
is read from the engine's log, its checkpoints and the settings file.

  picture    the open panel with the first start's settings, against explore-16
  languages  each language row, its mark and dune_language; the empty rows
  modes      the three mode rows, their marks and the settings they write
  restart    marks and knobs again after a new start of the engine
  talks      the panel's mark is the form the Duke's line then has, at once and
             after a new start, for every row and with speech muted
  texts      a language change seen in the commands, a talk and the book:
             the same pictures as a game started in that language
  sliders    tap and drag to both ends; a drag that began elsewhere moves nothing
  exits      Done, a tap outside, Escape, the compass, the book, passing time
  voice      VOICE TEST on the speech channel, stopped as the panel closes (Done,
             the book); silence with speech muted
  missing    a language without its files does nothing (a clone of DUNE.DAT
             with the Spanish commands spoilt)
  heard      each slider at both ends, in what the mixer sends out (SDL's disk
             driver, needs numpy): the voice and a sampled effect with the first,
             the music with the second, the music under a voice with the third

An engine without the panel (only its artwork) must fail every case.
"""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_dat  # noqa: E402

ENV = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')

# Screen places. The panel's origin is (40, 1) (ds:2886).
OPEN = (160, 171)            # "Mixer Panel" among the throne room's verbs
DONE = (160, 195)
TEST = (100, 128)
LIST_X = 207
LANGUAGES = {0: 0, 3: 1, 1: 2, 2: 3, 4: 4, 5: 5, 6: 6}  # ds:ceeb -> list row
MODE_ROWS = (10, 11, 12)     # Subtitles, Balloons, No Subtitles
SLIDER_X = (63, 101, 139)    # voices, music, music during voices


def row_tap(row):
    return (LIST_X, 43 + 7 * row)


def click(point):
    return ['click left %d %d' % point, 'wait 600']


def open_panel(point=OPEN):
    return click(point)


def parse_ini(path):
    domains, current = {}, None
    for line in path.read_text(errors='replace').splitlines():
        if line.startswith('[') and line.endswith(']'):
            current = domains.setdefault(line[1:-1], {})
        elif current is not None and '=' in line:
            key, value = line.split('=', 1)
            current[key] = value
    return domains


class Run:
    def __init__(self, args, name, script, stored=None, general=None, data=None, scripted=True, disk=False):
        out = args.out / name
        env = dict(ENV, SDL_AUDIODRIVER='disk', SDL_DISKAUDIOFILE=str(out / 'audio.raw')) if disk else ENV
        self.audio = out / 'audio.raw'
        self.saves, self.frames = out / 'saves', out / 'frames'
        self.saves.mkdir(parents=True)
        self.frames.mkdir()
        self.ini = out / 'game.ini'
        base = {'savepath': self.saves, 'dune_intro_start': 99, 'dune_floppy_start': 99, 'dune_rng_seed': 1}
        if scripted:
            (out / 'input.script').write_text('\n'.join(['wait 3000'] + script + ['quit']) + '\n')
            base.update(dune_checkpoint_dir=self.frames, dune_input=out / 'input.script',
                        dune_cd_voice_mode='player')
        base.update(general or {})
        game = {'gameid': 'dune', 'engineid': 'dune', 'path': data or args.cd_data, 'platform': 'pc'}
        game.update(stored or {})
        self.ini.write_text(''.join('[%s]\n%s\n' % (domain, ''.join('%s=%s\n' % kv for kv in keys.items()))
                                    for domain, keys in (('scummvm', base), ('dune', game))))
        log_path = self.saves / 'dune-ios.log'
        command = [str(args.engine), '-c', str(self.ini), '--gfx-mode=surfacesdl', '--no-fullscreen', 'dune']
        self.wrong = []
        with (out / 'stdout.log').open('w') as stream:
            if scripted:
                for _ in range(3):
                    result = subprocess.run(command, cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                            timeout=400)
                    if result.returncode == 0 or log_path.is_file():
                        break
                if result.returncode:
                    self.wrong.append('engine exit %d' % result.returncode)
            else:
                # A game that waits for the player: stop it once it has said
                # how it started.
                process = subprocess.Popen(command, cwd=out, env=ENV, stdout=stream, stderr=subprocess.STDOUT)
                deadline = time.time() + 120
                while time.time() < deadline and process.poll() is None:
                    if log_path.is_file() and 'Startup complete' in log_path.read_text(errors='replace'):
                        break
                    time.sleep(0.5)
                process.kill()
                process.wait()
        for audio in out.rglob('audio.raw'):
            if not disk:
                audio.unlink()
        self.output = (out / 'stdout.log').read_text(errors='replace')
        self.log = log_path.read_text(errors='replace') if log_path.is_file() else ''
        self.stored = parse_ini(self.ini).get('dune', {})

    def picture(self, name):
        path = self.frames / (name + '.png')
        if not path.is_file():
            self.wrong.append('no checkpoint ' + name)
            return Image.new('RGB', (320, 200))
        with Image.open(path) as image:
            return image.convert('RGB')

    def expect(self, truth, what):
        if not truth:
            self.wrong.append(what)

    def logged(self, *parts):
        position = 0
        for part in parts:
            found = self.log.find(part, position)
            if found < 0:
                self.wrong.append('missing or out of order in the log: ' + part)
                return
            position = found + len(part)


def lit(image, row):
    """Whether the list row carries the bright mark (the lit MIXR.HSQ frames)."""
    top = 40 + 7 * row
    bright = sum(1 for x in range(182, 226) for y in range(top, top + 7)
                 if image.getpixel((x, y))[0] >= 244 and image.getpixel((x, y))[1] >= 228)
    return bright >= 10


def marks(run, name):
    image = run.picture(name)
    return [row for row in range(13) if lit(image, row)]


def differing(a, b, box=(0, 0, 320, 200), tolerance=0):
    return [(x, y) for y in range(box[1], box[3]) for x in range(box[0], box[2])
            if max(abs(i - j) for i, j in zip(a.getpixel((x, y)), b.getpixel((x, y)))) > tolerance]


def case_picture(args):
    run = Run(args, 'picture', ['checkpoint room'] + open_panel() + ['checkpoint panel'])
    reference = args.captures / 'cd-explore'
    panel, room = run.picture('panel'), run.picture('room')
    with Image.open(reference / 'explore-16-leto-1.png') as image:
        original = image.convert('RGB')
    with Image.open(reference / 'explore-15-throne-room-back.png') as image:
        before = image.convert('RGB')
    # The capture converts the palette a little differently (tolerance 8).
    # Left out: the original's mouse pointer, the day's blinking sun, and the
    # few pixels that already differ in the room without the panel.
    skip = set(differing(room, before, (0, 152, 320, 200), 8))
    view = differing(panel, original, (0, 0, 320, 152), 8)
    below = [p for p in differing(panel, original, (0, 152, 320, 200), 8)
             if p not in skip and not (158 <= p[0] < 176 and 169 <= p[1] < 190)
             and not (4 <= p[0] < 22 and 180 <= p[1] < 199)]
    run.expect(not view, '%d pixels of the view differ from explore-16' % len(view))
    run.expect(len(below) == 0, '%d pixels of the command panel differ from explore-16' % len(below))
    run.expect(marks(run, 'panel') == [0, 12], 'marks %s, expected American and No Subtitles' % marks(run, 'panel'))
    return run.wrong


def case_languages(args):
    order = (3, 1, 2, 4, 5, 6, 0, 2)
    script = open_panel() + ['checkpoint first']
    for n, language in enumerate(order):
        script += click(row_tap(LANGUAGES[language])) + ['checkpoint l%d' % n]
    script += click((LIST_X, 99)) + ['checkpoint gap'] + click((LIST_X, 92)) + ['checkpoint above'] \
        + click(row_tap(3)) + click((236, 57)) + ['checkpoint beside'] + click(row_tap(3)) + click(DONE)
    run = Run(args, 'languages', script)
    # cfa0: a first start in American shows no text.
    run.expect(marks(run, 'first') == [0, 12], 'first marks %s' % marks(run, 'first'))
    for n, language in enumerate(order):
        expected = [LANGUAGES[language], 10]
        got = marks(run, 'l%d' % n)
        run.expect(got == expected, 'language %d: marks %s, expected %s' % (language, got, expected))
    run.logged(*['Mixer: language %d, mode 0' % (language + 1) for language in order])
    run.expect(marks(run, 'gap') == [3, 10], 'the empty row changed the marks: %s' % marks(run, 'gap'))
    run.expect(marks(run, 'above') == [6, 10], 'a tap just under Fremen: marks %s' % marks(run, 'above'))
    run.expect(marks(run, 'beside') == [2, 10], 'a tap beside Francais: marks %s' % marks(run, 'beside'))
    run.expect(run.stored.get('dune_language') == '3', 'dune_language=%s, expected 3' % run.stored.get('dune_language'))
    return run.wrong


def case_modes(args):
    wrong = []
    # name, stored before, general keys, row, expected settings, marks, log
    tables = (
        ('none', {'subtitles': 'true', 'speech_mute': 'true'}, {}, 12,
         {'subtitles': 'false', 'speech_mute': 'false'}, [0, 12], 'mode 2 chosen, 2 in use'),
        ('balloons', {}, {}, 11,
         {'subtitles': 'true', 'dune_speech_balloons': 'true'}, [0, 11], 'mode 1 chosen, 1 in use'),
        ('strip', {'subtitles': 'true', 'dune_speech_balloons': 'true'}, {}, 10,
         {'subtitles': 'true', 'dune_speech_balloons': 'false'}, [0, 10], 'mode 0 chosen, 0 in use'),
        ('muted', {}, {'dune_no_sound': 1}, 12,
         {'subtitles': 'false'}, [0, 10], 'mode 2 chosen, 0 in use'),
        # No subtitles, then another language: subtitles (a5d0).
        ('language', {'subtitles': 'false'}, {}, None,
         {'subtitles': 'true', 'dune_speech_balloons': 'false', 'dune_language': '2'}, [2, 10],
         'Mixer: language 2, mode 0'),
    )
    for name, stored, general, row, expected, rows, line in tables:
        script = open_panel() + ['checkpoint before']
        script += click(row_tap(row if row is not None else LANGUAGES[1])) + ['checkpoint after'] + click(DONE)
        script += open_panel() + ['checkpoint again'] + click(DONE)
        run = Run(args, 'modes-' + name, script, stored=stored, general=general)
        if name == 'language':
            run.expect(marks(run, 'before') == [0, 12], 'marks before %s' % marks(run, 'before'))
        for key, value in expected.items():
            run.expect(run.stored.get(key) == value, '%s=%s, expected %s' % (key, run.stored.get(key), value))
        for point in ('after', 'again'):
            run.expect(marks(run, point) == rows, 'marks %s %s, expected %s' % (point, marks(run, point), rows))
        run.logged(line)
        wrong += [name + ': ' + w for w in run.wrong]
    # The balloons box of the game's options alone, with nothing chosen for
    # text and speech.
    boxed = Run(args, 'modes-box', open_panel() + ['checkpoint found'] + click(DONE),
                stored={'dune_speech_balloons': 'true'})
    boxed.expect(marks(boxed, 'found') == [0, 11], 'marks %s, expected American and Balloons' % marks(boxed, 'found'))
    wrong += ['box: ' + w for w in boxed.wrong]
    # The engine follows at once: the Duke speaks in a balloon after the tap,
    # as in a game that starts in that mode.
    talk = ['click left 160 179', 'wait 2500', 'checkpoint talk']
    tapped = Run(args, 'modes-shown', open_panel() + click(row_tap(11)) + click(DONE) + talk)
    balloons = Run(args, 'modes-shown-balloon', open_panel() + click(DONE) + talk, general={'dune_cd_voice_mode': 1})
    strip = Run(args, 'modes-shown-strip', open_panel() + click(DONE) + talk, general={'dune_cd_voice_mode': 0})
    left = differing(tapped.picture('talk'), balloons.picture('talk'))
    tapped.expect(not left, '%d pixels of the talk differ from a game started with balloons' % len(left))
    tapped.expect(len(differing(tapped.picture('talk'), strip.picture('talk'))) > 500, 'the talk is still a strip')
    return wrong + ['shown: ' + w for w in tapped.wrong + balloons.wrong + strip.wrong]


def case_restart(args):
    wrong = []
    for name, row, mode in (('balloons', 11, 1), ('none', 12, 2)):
        first = Run(args, 'restart-%s-1' % name,
                    open_panel() + click(row_tap(LANGUAGES[2])) + click(row_tap(row))
                    + ['button-down left 101 60', 'wait 100', 'button-up left 101 60', 'wait 300',
                       'checkpoint left'] + click(DONE))
        # The same settings file, a new start: by hand once, scripted once.
        second = Run(args, 'restart-%s-2' % name, open_panel() + ['checkpoint found'], stored=first.stored)
        second.expect(marks(second, 'found') == [3, row], 'marks after the new start: %s' % marks(second, 'found'))
        kept = differing(first.picture('left'), second.picture('found'), (40, 1, 250, 143))
        second.expect(not kept, '%d pixels of the panel differ after the new start' % len(kept))
        # A checkpoint folder only skips the intro; without an input script
        # the settings alone give the mode.
        third = Run(args, 'restart-%s-3' % name, [], stored=first.stored, scripted=False,
                    general={'dune_checkpoint_dir': args.out / ('restart-%s-1' % name) / 'frames'})
        third.logged('Text: language 3, mode %d at the start' % mode)
        wrong += [name + ': ' + w for w in first.wrong + second.wrong + third.wrong]
    return wrong


# Leto's mouth in his talk: a voiced face keeps the line's last mouth, a silent one
# shows its talking set.
MOUTH = (64, 56, 104, 80)


def case_talks(args):
    """What the panel marks is what the next talk shows, and still after a new start."""
    wrong = []
    talk = ['click left 160 179', 'wait 2500', 'checkpoint talk']
    forced = {}
    for mode in (0, 1, 2):
        run = Run(args, 'talks-mode-%d' % mode, open_panel() + click(DONE) + talk,
                  general={'dune_cd_voice_mode': mode})
        forced[mode] = run.picture('talk')
        wrong += ['mode %d: %s' % (mode, w) for w in run.wrong]
    for a, b in ((0, 1), (0, 2), (1, 2)):
        if len(differing(forced[a], forced[b], (0, 0, 320, 152))) < 500:
            wrong.append('modes %d and %d draw the same talk' % (a, b))
    # name, stored settings, the row tapped (None: none), the mode in use
    table = (
        ('first', {}, None, 2),
        ('subtitles', {}, 10, 0),
        ('balloons', {}, 11, 1),
        ('none', {'subtitles': 'true'}, 12, 2),
        ('box', {'dune_speech_balloons': 'true'}, None, 1),
        ('speech-muted', {'subtitles': 'false', 'speech_mute': 'true'}, None, 0),
        ('speech-muted-box', {'subtitles': 'false', 'speech_mute': 'true', 'dune_speech_balloons': 'true'}, None, 1),
    )
    for name, stored, row, mode in table:
        tap = click(row_tap(row)) if row is not None else []
        first = Run(args, 'talks-%s-1' % name, open_panel() + tap + ['checkpoint found'] + click(DONE) + talk,
                    stored=stored)
        second = Run(args, 'talks-%s-2' % name, open_panel() + ['checkpoint found'] + click(DONE) + talk,
                     stored=first.stored)
        for when, run in (('at once', first), ('after a new start', second)):
            run.expect(marks(run, 'found') == [0, 10 + mode],
                       '%s: marks %s, expected mode %d' % (when, marks(run, 'found'), mode))
            left = differing(run.picture('talk'), forced[mode], (0, 0, 320, 152))
            if name.startswith('speech-muted'):
                left = [(x, y) for x, y in left
                        if not (MOUTH[0] <= x < MOUTH[2] and MOUTH[1] <= y < MOUTH[3])]
            run.expect(not left, '%s: %d pixels of the talk differ from mode %d' % (when, len(left), mode))
        second.logged('Text: language 1, mode %d at the start' % mode)
        wrong += [name + ': ' + w for w in first.wrong + second.wrong]
    return wrong


def case_texts(args):
    def script(taps):
        steps = open_panel()
        for tap in taps:
            steps += click(tap)
        steps += click(DONE) + ['wait 800', 'checkpoint rooms']
        steps += ['click left 160 179', 'wait 2500', 'checkpoint talk']
        for _ in range(8):
            steps += ['click left 160 80', 'wait 500']
        steps += ['click left 48 166', 'wait 3000', 'checkpoint book',
                  'click left 160 163', 'wait 3000', 'checkpoint page']
        return steps

    # English with its text, to compare the other languages' talks with.
    english = Run(args, 'texts-english', script([]), stored={'subtitles': 'true'})
    wrong = list(english.wrong)
    for language, name in ((2, 'deutsch'), (6, 'fremen')):
        switched = Run(args, 'texts-%s-switched' % name, script([row_tap(LANGUAGES[language])]))
        started = Run(args, 'texts-%s-started' % name, script([]), stored={'dune_language': language + 1})
        for point in ('rooms', 'talk', 'book', 'page'):
            left = differing(switched.picture(point), started.picture(point))
            switched.expect(not left, '%s: %d pixels differ from a game started in this language' % (point, len(left)))
            same = differing(switched.picture(point), english.picture(point))
            switched.expect(len(same) > 40, '%s: still the English picture' % point)
        wrong += [name + ': ' + w for w in switched.wrong + started.wrong]
    back = Run(args, 'texts-back', script([row_tap(LANGUAGES[2]), row_tap(LANGUAGES[0])]))
    for point in ('rooms', 'talk', 'book', 'page'):
        left = differing(back.picture(point), english.picture(point))
        back.expect(not left, '%s: %d pixels differ after German and back' % (point, len(left)))
    return wrong + ['back: ' + w for w in back.wrong]


def case_sliders(args):
    music, voices, during = SLIDER_X[1], SLIDER_X[0], SLIDER_X[2]

    def down(x, y):
        return ['button-down left %d %d' % (x, y), 'wait 100']

    def move(x, y):
        return ['move %d %d' % (x, y), 'wait 100']

    def up(x, y):
        return ['button-up left %d %d' % (x, y), 'wait 200']

    script = open_panel() + ['checkpoint start']
    script += down(voices, 60) + move(250, 199) + up(250, 199) + move(voices, 30)   # voices to the bottom
    script += click((music, 30)) + move(music, 101)                                  # a tap: music to the top
    script += down(during + 8, 101) + move(during, 0) + move(10, 60) + up(10, 60)    # drag, then off the column
    script += down(160, 80) + move(voices, 30) + up(voices, 30)                      # began on no slider
    script += down(voices, 110) + move(voices, 30) + up(voices, 30)                  # began on a balance knob
    script += ['checkpoint end'] + click(DONE)
    run = Run(args, 'sliders', script)
    expected = {'dune_voice_level': '3', 'dune_music_level': '255', 'dune_music_voice_level': '163'}
    for key, value in expected.items():
        run.expect(run.stored.get(key) == value, '%s=%s, expected %s' % (key, run.stored.get(key), value))
    run.logged('dune_voice_level = 163', 'dune_voice_level = 3', 'dune_music_level = 255',
               'dune_music_voice_level = 3', 'dune_music_voice_level = 255', 'dune_music_voice_level = 163')
    # The knob (22 x 5 at 40 + x, 35 + (255 - level) / 4) where it was left.
    start, end = run.picture('start'), run.picture('end')
    knob = start.crop((55, 35, 71, 40))
    for x, level in ((52, 3), (90, 255), (128, 163)):
        top = 35 + ((255 - level) >> 2)
        run.expect(not differing(knob, end.crop((x + 3, top, x + 19, top + 5)), (0, 0, 16, 5)),
                   'no knob at level %d' % level)
    again = Run(args, 'sliders-again', open_panel() + ['checkpoint found'], stored=run.stored)
    kept = differing(end, again.picture('found'), (40, 1, 174, 118))
    again.expect(not kept, '%d pixels of the sliders differ after a new start' % len(kept))
    return run.wrong + again.wrong


def case_exits(args):
    script = ['checkpoint room']
    ways = (('done', click(DONE)), ('left', click((20, 60))), ('right', click((300, 60))),
            ('under', click((160, 148))),
            # The pointer off the rows first: a key leaves it on the row that opened
            # the panel, which the room then draws lit (the row under the pointer).
            ('escape', ['move 20 60', 'key ESCAPE', 'wait 600']))
    for name, way in ways:
        script += open_panel() + ['checkpoint open-' + name] + way + ['checkpoint ' + name]
    # Inside the panel on nothing; the music's submenus keep the panel.
    script += open_panel() + click((160, 80)) + ['checkpoint inside'] + click((160, 179)) \
        + ['checkpoint order'] + click((160, 179)) + click((160, 187)) + ['checkpoint quit'] \
        + click((160, 171)) + ['checkpoint stayed', 'move 160 179', 'wait 600', 'checkpoint lit'] + click(DONE)
    # The compass: Paul walks on; in the next room the verb is the third row.
    third = (160, 179)
    script += open_panel() + click((275, 164)) + ['wait 800', 'checkpoint walked']
    script += open_panel(third) + click((48, 166)) + ['wait 3000', 'checkpoint book'] + click((275, 176)) \
        + ['wait 3000', 'checkpoint closed']
    script += open_panel(third) + ['key DOWN', 'wait 1200', 'checkpoint back']
    script += open_panel() + ['periods 1', 'wait 1500', 'checkpoint later']
    run = Run(args, 'exits', script)
    room = run.picture('room')
    for name, _ in ways:
        run.expect(marks(run, 'open-' + name) != [], 'no panel before ' + name)
        left = differing(run.picture(name), room)
        run.expect(not left, 'after %s: %d pixels differ from the room' % (name, len(left)))
    for name in ('inside', 'order', 'quit', 'stayed'):
        run.expect(marks(run, name) == [0, 12], 'the panel is gone at ' + name)  # first start: no text
    # The third row is lit under the pointer (explore-54-evening).
    rows = [point for point in differing(run.picture('lit'), run.picture('stayed')) if point[1] >= 152]
    run.expect(rows and all(176 <= y < 184 for _, y in rows), 'the row under the pointer is not lit')
    for name in ('walked', 'book', 'closed', 'back', 'later'):
        run.expect(marks(run, name) == [], 'the panel is left on the screen at ' + name)
    run.expect(len(differing(run.picture('walked'), room)) > 2000, 'the compass did not walk')
    run.logged('closed (Done)', 'closed (outside)', 'closed (outside)', 'closed (outside)', 'closed (Escape)',
               'closed (Done)', 'closed (a control)', 'Room 9 of place 0', 'closed (a control)', 'Book: opened',
               'closed (compass)', 'Room 10 of place 0', 'closed (time passes)')
    return run.wrong


def case_voice(args):
    script = open_panel() + click(TEST) + click(DONE)
    # Then a second time, cut by the book.
    run = Run(args, 'voice', script + open_panel() + click(TEST) + click((48, 166)))
    # a553: PF004 on the speech channel, so the music goes down under it.
    run.logged('Voice: PF\\PF004', 'Mixer: voice test plays', 'Voice: stopped (panel closed)', 'closed (Done)',
               'Voice: PF\\PF004', 'Voice: stopped (panel closed)', 'closed (a control)', 'Book: opened')
    run.expect('Unhandled code' not in run.output, "ScummVM's VOC decoder read the recording")
    muted = Run(args, 'voice-muted', script, stored={'speech_mute': 'true'})
    muted.logged('Mixer: voice test is silent', 'closed (Done)')
    muted.expect('Voice: PF' not in muted.log, 'a voice with speech muted')
    return run.wrong + muted.wrong


def case_missing(args):
    data = args.out / 'missing-data'
    data.mkdir()
    for name in ('DUNE.DAT', 'DNCDPRG.EXE'):
        # A clone where the file system can make one; the game's own file is
        # not written.
        if subprocess.run(['cp', '-c', str(args.cd_data / name), str(data / name)], stderr=subprocess.DEVNULL).returncode:
            shutil.copyfile(args.cd_data / name, data / name)
    # The Spanish command bank spoilt: its data lies far past the bytes the
    # game is detected by.
    with (data / 'DUNE.DAT').open('r+b') as archive:
        count = struct.unpack('<H', archive.read(2))[0]
        directory = archive.read(25 * count)
        at = directory.find(b'COMMAND6.HSQ\0')
        offset = struct.unpack_from('<I', directory, at + 20)[0]
        archive.seek(offset)
        archive.write(bytes(16))
    script = open_panel() + ['checkpoint before'] + click(row_tap(LANGUAGES[5])) + ['checkpoint after'] + click(DONE)
    try:
        run = Run(args, 'missing', script, data=data)
    finally:
        shutil.rmtree(data)
    run.logged('Mixer: language 6 has no files')
    run.expect(marks(run, 'after') == [0, 12], 'marks %s' % marks(run, 'after'))
    run.expect(not differing(run.picture('before'), run.picture('after')), 'the picture changed')
    run.expect('dune_language' not in run.stored, 'dune_language=%s was stored' % run.stored.get('dune_language'))
    return run.wrong


RATE = 44100


def recording(args, name):
    """The samples of a VOC of DUNE.DAT, at the mixer's rate."""
    import numpy as np
    voc = dune_dat.Dat(str(args.cd_data / 'DUNE.DAT')).load(name)
    offset, pcm, rate = struct.unpack_from('<H', voc, 20)[0], b'', 0
    while offset + 4 <= len(voc) and voc[offset]:
        size = int.from_bytes(voc[offset + 1:offset + 4], 'little')
        if voc[offset] == 1:
            rate = 1000000 // (256 - voc[offset + 4])
            pcm += bytes(voc[offset + 6:offset + 4 + size])
        elif voc[offset] == 2:
            pcm += bytes(voc[offset + 4:offset + 4 + size])
        offset += 4 + size
    wave = np.frombuffer(pcm, dtype=np.uint8).astype(np.float64) - 128
    return np.interp(np.arange(0, len(wave), rate / RATE), np.arange(len(wave)), wave) * 256


def output(run):
    """The left channel of what the mixer sent out; the file is deleted."""
    import numpy as np
    if not run.audio.exists():
        return np.zeros(RATE)
    pcm = np.frombuffer(run.audio.read_bytes(), dtype='<i2').astype(np.float64)
    run.audio.unlink()
    return pcm[0::2]


def best(haystack, needle):
    """Where needle fits best, the normalised correlation and the gain there."""
    import numpy as np
    if len(haystack) <= len(needle):
        return 0, 0.0, 0.0
    size = 1
    while size < len(haystack) + len(needle):
        size *= 2
    places = len(haystack) - len(needle)
    corr = np.fft.irfft(np.fft.rfft(haystack, size) * np.conj(np.fft.rfft(needle, size)), size)[:places]
    total = np.concatenate(([0.0], np.cumsum(haystack * haystack)))
    energy = total[len(needle):len(needle) + places] - total[:places]
    scale = np.sqrt(np.maximum(energy, 1.0)) * np.linalg.norm(needle)
    match = np.where(energy > 100, corr / scale, 0.0)
    at = int(np.argmax(match))
    return at, float(match[at]), float(corr[at] / np.dot(needle, needle))


def decibels(ratio):
    import math
    return 20 * math.log10(max(ratio, 1e-5))


def against(run, control):
    """100 ms pieces of @run's loudness over @control's, the two lined up on the music at the start."""
    import numpy as np
    needle = run[int(1.5 * RATE):int(3 * RATE)]
    at, match, _ = best(control[:8 * RATE], needle)
    shift = at - int(1.5 * RATE)
    window = RATE // 10
    loud = np.nonzero(np.abs(control) > 16)[0]
    end = min(len(run), (int(loud[-1]) if len(loud) else 0) - shift) - window
    out = []
    for start in range(max(RATE, -shift), end - window, window):
        a, b = run[start:start + window], control[start + shift:start + shift + window]
        level = np.sqrt(np.mean(b * b))
        out.append((start / RATE, np.sqrt(np.mean(a * a)) / level if level > 50 else None))
    return out, match


def case_heard(args):
    try:
        import numpy  # noqa: F401
    except ImportError:
        print('SKIP heard (no numpy)')
        return []
    wrong = []
    common = {'output_rate': RATE, 'music_volume': 192, 'sfx_volume': 192, 'speech_volume': 192}
    top, bottom = 36, 101
    silent = dict(common, dune_no_music=1, dune_real_time='true')  # the page's sound needs the clock

    # The first slider: VOICE TEST, then a page of the book turned (SN2).
    voice, page = recording(args, 'PF\\PF004O.VOC'), recording(args, 'SN2.HSQ')
    gains = {}
    for end, y in (('top', top), ('bottom', bottom)):
        # By the clock: the panel and the book take their time to open.
        script = open_panel() + ['wait 2000'] + click((SLIDER_X[0], y)) + click(TEST) + ['wait 5000'] + click(DONE) \
            + ['wait 2000'] + click((48, 166)) + ['wait 3000'] + click((53, 181)) + ['wait 2500']
        run = Run(args, 'heard-voices-' + end, script, general=silent, disk=True)
        out = output(run)
        # A second of the voice: the converter's steps drift over a whole file.
        for what, needle in (('voice', voice[RATE // 2:RATE * 3 // 2]), ('effect', page[:RATE // 2])):
            _, match, gain = best(out, needle)
            run.expect(match > 0.7, 'the %s is not in the output (correlation %.2f)' % (what, match))
            gains[what, end] = gain
        wrong += ['voices %s: %s' % (end, w) for w in run.wrong]
    for what in ('voice', 'effect'):
        ratio = gains[what, 'bottom'] / max(gains[what, 'top'], 1e-9)
        print('     %s: gain %.3f at the top, %.4f at the bottom (%.1f dB)' %
              (what, gains[what, 'top'], gains[what, 'bottom'], decibels(ratio)))
        if not (gains[what, 'top'] > 0.3 and ratio < 0.05):
            wrong.append('the %s does not follow the first slider' % what)

    # The second slider: the song alone, at the top and then at the bottom.
    still = click((160, 80))  # on the panel, on nothing: the same waits
    music = open_panel() + ['wait 3000'] + click((SLIDER_X[1], top)) + ['wait 4000'] \
        + click((SLIDER_X[1], bottom)) + ['wait 5000']
    control = open_panel() + ['wait 3000'] + still + ['wait 4000'] + still + ['wait 5000']
    reference = output(Run(args, 'heard-music-control', control, general=common, disk=True))
    ratios, match = against(output(Run(args, 'heard-music', music, general=common, disk=True)), reference)
    import numpy as np
    high = [r for t, r in ratios if r is not None and 5.0 < t < 8.0]
    low = [r for t, r in ratios if r is not None and 11.0 < t < 14.0]
    if match < 0.9 or not high or not low:
        wrong.append('music: the runs cannot be compared (correlation %.2f)' % match)
    else:
        high, low = float(np.median(high)), float(np.median(low))
        print('     music against the untouched run: %.2f at the top, %.4f at the bottom (%.1f dB)' %
              (high, low, decibels(low)))
        if not (0.9 < high < 1.1 and low < 0.05):
            wrong.append('the music does not follow the second slider (%.2f, %.3f)' % (high, low))

    # The third: the voice turned down, VOICE TEST with the music under it left as it is, then silenced.
    def under(test):
        return open_panel() + click((SLIDER_X[0], bottom)) + click((SLIDER_X[2], top)) + ['wait 1500'] \
            + click(test) + ['wait 5000'] + click((SLIDER_X[2], bottom)) + click(test) + ['wait 10000']
    reference = output(Run(args, 'heard-under-control', under((160, 80)), general=common, disk=True))
    run = Run(args, 'heard-under', under(TEST), general=common, disk=True)
    ratios, match = against(output(run), reference)
    wrong += run.wrong
    values = [r for _, r in ratios if r is not None]
    # The tests are about 6 s apart: each half of the run holds one.
    cut = ratios[0][0] + 7.0 if ratios else 0
    first = [r for t, r in ratios if r is not None and t < cut]
    second = [r for t, r in ratios if r is not None and t >= cut]
    if match < 0.9 or not values or not first or not second:
        wrong.append('under a voice: the runs cannot be compared (correlation %.2f)' % match)
    else:
        back = max(values[-20:])  # the music returns when the voice is over
        print('     music under a voice against none: at least %.2f with the slider at the top, %.4f at the '
              'bottom (%.1f dB), %.2f afterwards' % (min(first), min(second), decibels(min(second)), back))
        if not (min(first) > 0.9 and min(second) < 0.05 and back > 0.5):
            wrong.append('the music under a voice does not follow the third slider (%.2f, %.3f, %.2f)' %
                         (min(first), min(second), back))
    return wrong


CASES = {'picture': case_picture, 'languages': case_languages, 'modes': case_modes, 'restart': case_restart,
         'talks': case_talks, 'texts': case_texts, 'sliders': case_sliders, 'exits': case_exits, 'voice': case_voice,
         'missing': case_missing, 'heard': case_heard}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('cases', nargs='*', metavar='case', help='one of %s (default: all)' % ', '.join(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--cd-data', type=Path, required=True, help='folder with DUNE.DAT and DNCDPRG.EXE')
    parser.add_argument('--captures', type=Path, required=True, help="the original's captured pictures")
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    for name in ('engine', 'cd_data', 'captures', 'out'):
        setattr(args, name, getattr(args, name).resolve())
    args.out.mkdir(parents=True)
    failed = 0
    for name in args.cases or CASES:
        try:
            wrong = CASES[name](args)
        except Exception as error:  # a missing checkpoint or log is a failure too
            wrong = ['%s: %s' % (type(error).__name__, error)]
        failed += bool(wrong)
        print('%s %s%s' % ('FAIL' if wrong else 'PASS', name, ': ' + '; '.join(wrong) if wrong else ''), flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
