#!/usr/bin/env python3
"""check_cd_voices.py ENGINE OUTPUT --data CD_FOLDER [--floppy FLOPPY_FOLDER] [--only PART ...]

The DOS CD's voices in the talks and in the troop popup, run headless with the
SDL dummy driver (the audio part with SDL's disk driver). Parts:

  count     dune_test_voices: every page of DIALOGUE has the recording it should
  talk      the Duke and Jessica by taps: several lines, " WHAT ? ", a line cut
            off by the next tap and by the compass; every name in the log is
            computed here again from DIALOGUE, PHRASE and COMMAND
  takes     a troop's line with an inserted name chooses its take letter
  orders    "Show me where ..." (PO15E) and the answer
  message   a report told in person, with the place's name after it
  water     a line of three pages; the Water of Life waits for Stilgar's voice
            and ignores taps
  stops     a load, a new game and the game's end stop a voice; the COMM room's
            narrator takes no tap
  modes     the same line with no text, in the strip and in a balloon
  balloon   the balloon's box in mode 1: the speaker's left edge, the three rectangles
  tall      a page longer than any balloon is drawn whole, in one
  starts    the mode a first start gives in English and French, with ScummVM's
            subtitles, speech_mute, mute and the speech volume, and on the floppy
  sound     the recording comes out of the mixer, and the music goes down under
            it and comes back (needs numpy)

The game files are the user's own; nothing of them is stored. audio.raw files
are deleted.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_dat  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FAILED = []


def check(ok, name, detail=''):
    print('%s cd voices: %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok or not detail else ' (%s)' % detail),
          flush=True)
    if not ok:
        FAILED.append(name)


# ---- the game's data, read here by itself ----------------------------------------

class Data:
    def __init__(self, folder):
        dat = dune_dat.Dat(str(folder / 'DUNE.DAT'))
        self.dialogue = dat.load('DIALOGUE.HSQ')
        self.phrases = [dat.load('PHRASE11.HSQ'), dat.load('PHRASE12.HSQ')]
        self.commands = dat.load('COMMAND1.HSQ')
        self.files = dat
        self.split = self.word(self.dialogue, 0x60)
        # The first list of each group that is not empty gives the group's base (cfb9).
        self.base = []
        self.group_of = {}
        for group in range(17):
            base = None
            for lst in range(8):
                for offset, entry in self.entries(group, lst):
                    self.group_of[offset] = group
                    if base is None:
                        base = self.number(entry) - 1
            self.base.append(base)

    @staticmethod
    def word(data, offset):
        return struct.unpack_from('<H', data, offset)[0]

    def entries(self, group, lst):
        offset = self.word(self.dialogue, (group * 8 + lst) * 2)
        while offset + 4 <= len(self.dialogue) and self.dialogue[offset:offset + 2] != b'\xff\xff':
            yield offset, self.dialogue[offset:offset + 4]
            offset += 4

    @staticmethod
    def number(entry):
        return ((entry[2] << 8) | entry[3]) & 0x3ff

    def string(self, table, index):
        offset = self.word(table, index * 2)
        end = offset
        while table[end] != 0xff:
            end += 1
        return bytes(table[offset:end])

    def phrase(self, offset):
        entry = self.dialogue[offset:offset + 4]
        return self.string(self.phrases[1 if offset >= self.split else 0], self.number(entry) - 1)

    def command_id(self, text):
        for i in range(self.word(self.commands, 0) // 2):
            if self.string(self.commands, i).strip() == text.encode():
                return i + 1
        raise ValueError('no command %r' % text)

    def name(self, offset, speaker, page=0, take=0, outside=False):
        """The file of entry @offset said by @speaker (a6cc, a8bc)."""
        group = self.group_of[offset]
        speaker = min(speaker, 14)
        number = self.number(self.dialogue[offset:offset + 4])
        number = number - self.base[16] + 999 if group == 16 else number - self.base[speaker]
        letter = chr(65 + speaker)
        value = page | take
        return 'P%s\\P%s%03X%s%s.VOC' % (letter, letter, number, 'O' if outside else 'I',
                                          chr(65 + value) if value else '')


# ---- runs -----------------------------------------------------------------------

class Runner:
    def __init__(self, engine, out, data):
        self.engine, self.out, self.data = engine, out, data

    def config(self, name, script=None, extra=(), music=False, intro_keys=True):
        run = self.out / name
        shutil.rmtree(run, ignore_errors=True)
        (run / 'saves').mkdir(parents=True)
        (run / 'frames').mkdir()
        lines = ['[scummvm]', 'savepath=%s' % (run / 'saves')]
        if script is not None:
            (run / 'input.script').write_text(script)
            lines += ['dune_input=%s' % (run / 'input.script'), 'dune_checkpoint_dir=%s' % (run / 'frames')]
        if intro_keys:
            lines += ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']
        if not music:
            lines.append('dune_no_music=1')
        lines += list(extra)
        (run / 'engine.ini').write_text('\n'.join(lines) + '\n')
        return run

    def command(self, run, data):
        return [str(self.engine), '-c', str(run / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                '--path=%s' % data, 'dune']

    def run(self, name, script=None, extra=(), music=False, audio='dummy', data=None, timeout=240):
        run = self.config(name, script, extra, music)
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER=audio,
                   SDL_DISKAUDIOFILE=str(run / 'audio.raw'))
        with open(run / 'stdout.log', 'w') as stream:
            try:
                subprocess.run(self.command(run, data or self.data), cwd=run, env=env, stdout=stream,
                               stderr=subprocess.STDOUT, timeout=timeout)
            except subprocess.TimeoutExpired:
                check(False, '%s: the run ends' % name)
        return run

    @staticmethod
    def log(run):
        path = run / 'saves' / 'dune-ios.log'
        return path.read_text(errors='replace').splitlines() if path.exists() else []


def voices(lines):
    """(entry offset or None, speaker, file, rest) of each voice started."""
    offset = speaker = None
    out = []
    for line in lines:
        m = re.match(r'Conversation: character (\d+), list', line)
        if m:
            speaker = int(m.group(1))
        m = re.match(r'Dialogue: entry (\d+), ', line)
        if m:
            offset = int(m.group(1))
        m = re.match(r'Voice: (P\w\\\w+\.VOC), (\d+) ms(.*)', line)
        if m:
            out.append((offset, speaker, m.group(1), m.group(3)))
    return out


def stops(lines):
    """(why, at, of) of each voice stopped before its end."""
    return [(m.group(1), int(m.group(2)), int(m.group(3))) for m in
            (re.match(r'Voice: stopped \((.*)\) at (\d+) of (\d+) ms', l) for l in lines) if m]


# ---- the parts ------------------------------------------------------------------

def part_count(runner, data):
    run = runner.run('count', extra=['dune_test_voices=1'])
    lines = [l for l in runner.log(run) if l.startswith('Voices:')]
    check('Voices: groups 0-15: 1001 page(s), 999 with a recording, 2 without' in lines,
          'every page of the groups 0 to 15 but two has a recording', str(lines[-4:]))
    missing = [l for l in lines if l.startswith('Voices: no recording for group ') and ' group 16 ' not in l]
    check([re.sub(r'.*sentence (\d+) .*', r'\1', l) for l in missing] == ['156', '157'],
          "the two without are the Emperor's sentences 156 and 157", str(missing))
    check('Voices: group 16 lists 4-5: 19 page(s), 19 with a recording, 0 without' in lines,
          "every message has a recording in a sender's folder")
    check(any(re.match(r'Voices: \d+ file\(s\) read, 0 unreadable', l) for l in lines), 'every file can be read')


# The Duke is row 3 of the throne room; the talk's rows are TALK TO ME, the
# companion verb, " WHAT ? " and STOP TALKING; Jessica is in room 4.
TALK = '''wait 1500
click left 160 180      # DUKE LETO ATREIDES: his first line
wait 700
checkpoint speaking
wait 5000               # it is said to its end; nothing goes on by itself
checkpoint over
click left 160 80       # view: the next line
wait 900
click left 160 179      # " WHAT ? " while it is spoken: again
wait 900
click left 160 80       # view: the next line, the one before cut off
wait 900
click left 289 177      # compass right: the talk is left while the line is spoken
wait 1500
checkpoint left
click left 261 177      # compass left: back to the throne room
wait 1200
click left 274 186      # compass down: room 4, Jessica
wait 1500
checkpoint room4
click left 160 180      # her row
wait 900
checkpoint jessica
quit
'''


def part_talk(runner, data):
    run = runner.run('talk', TALK, ['dune_cd_voice_mode=2', 'dune_rng_seed=1', 'dune_real_time=true'])
    lines = runner.log(run)
    said = voices(lines)
    check(len(said) >= 5, 'the talks are spoken', '%d voice(s)' % len(said))
    if len(said) < 5:
        return
    wrong = ['%s for entry %s' % (name, offset) for offset, speaker, name, _ in said
             if offset is None or name != data.name(offset, speaker)]
    check(not wrong, 'each voice is the line on the screen, by DIALOGUE', '; '.join(wrong))
    words = [l for l in lines if l.startswith('Dialogue: entry ')]
    check(all(data.phrase(said[i][0]).split()[0] in data.phrase(said[i][0]) and
              any(data.phrase(said[i][0]).split(b' ')[0].decode('latin1') in w for w in words) for i in range(3)),
          'the lines are PHRASE\'s')
    check(said[1][2] == said[2][2], '" WHAT ? " says the same file again', '%s, %s' % (said[1][2], said[2][2]))
    check(len({n for _, _, n, _ in said[:2] + said[3:]}) == len(said) - 1, 'no other line is said twice')
    check(said[0][2].startswith('PA\\') and said[-1][2].startswith('PB\\'),
          "the Duke's folder, then Jessica's", '%s, %s' % (said[0][2], said[-1][2]))
    order = [l for l in lines if l.startswith('Voice: ')]
    first = order.index(next(l for l in order if said[0][2] in l))
    check(order[first + 1] == 'Voice: over', 'the first line is said to its end, and nothing follows by itself',
          order[first + 1])
    cut = stops(lines)
    check([w for w, _, _ in cut[:3]] == ['next line', 'WHAT ?', 'next line'][-len(cut[:3]):] or
          [w for w, _, _ in cut[:2]] == ['WHAT ?', 'next line'], 'a tap cuts the voice that sounds', str(cut))
    check(all(at < of for _, at, of in cut), 'cut before their ends')
    check(any(w == 'talk over' for w, _, _ in cut), 'leaving the talk by the compass stops the voice', str(cut))
    from PIL import Image, ImageChops
    speaking = Image.open(run / 'frames' / 'speaking.png').convert('RGB').crop((90, 156, 230, 167))
    over = Image.open(run / 'frames' / 'over.png').convert('RGB').crop((90, 156, 230, 167))
    check(ImageChops.difference(speaking, over).getbbox() is not None,
          'the talk row reads otherwise while the voice sounds')


def part_takes(runner, data):
    run = runner.run('takes', 'wait 1000\nquit\n', ['dune_cd_voice_mode=2', 'dune_rng_seed=1',
                                                     'dune_story_setup=search-equipment'])
    lines = runner.log(run)
    # The words the engine printed for each entry, the item's name among them.
    words = {int(m.group(1)): m.group(2) for m in
             (re.match(r'Dialogue: entry (\d+), .*?page\(s\): "(.*)"', l) for l in lines) if m}
    found = 0
    for offset, _, name, _ in voices(lines):
        if offset is None or 'some bulbs' not in words.get(offset, ''):
            continue
        phrase = data.phrase(offset)
        # "... to search for \x83.": the item's name chooses the take (8a3b),
        # its COMMAND id less 0xe8; the place's names (0x81, 0x82) choose none.
        if not (phrase.startswith(b'My troop is go') and b'\x83' in phrase and name.startswith('PO\\')):
            continue
        take = data.command_id('some bulbs') - 0xe8
        found += 1
        if name != data.name(offset, 14, take=take) and name != data.name(offset, 14, take=take, outside=True):
            check(False, 'the take of an inserted name', '%s, expected take %s' % (name, chr(65 + take)))
            return
    check(found >= 2, 'a line with an inserted name has the take of that name', '%d line(s)' % found)


def part_orders(runner, data):
    script = ('wait 3000\nclick left 160 187      # MOVE TROOP\nwait 1500\n'
              'click left 196 81       # a place on the popup\'s map\nwait 3000\nquit\n')
    run = runner.run('orders', script, ['dune_cd_voice_mode=2', 'dune_rng_seed=1', 'dune_real_time=true',
                                        'dune_story_setup=voice-orders'])
    lines = runner.log(run)
    names = [n for _, _, n, _ in voices(lines)]
    prompt = data.command_id('Show me where you want me to go...') + 0x10a
    check(len(names) == 3 and names[1] == 'PO\\PO%03XI.VOC' % prompt,
          'the contact line, the prompt PO%03X and the answer are spoken' % prompt, str(names))
    check(any(w == 'next line' for w, _, _ in stops(lines)), 'a new popup line cuts the one before')
    at = [i for i, l in enumerate(lines) if l.startswith('Troops: troop 1 answers')]
    check(bool(at) and 'Voice: over' in lines[at[0]:], 'the answer is said out over the map')


def part_message(runner, data):
    run = runner.run('message', 'wait 14000\nquit\n', ['dune_cd_voice_mode=2', 'dune_rng_seed=1',
                                                       'dune_real_time=true', 'dune_story_setup=voice-message'])
    said = [v for v in voices(runner.log(run)) if v[2].startswith('PO\\')]
    check(len(said) == 1, "the Fremen's report in person is spoken", str(said))
    if not said:
        return
    offset, _, name, rest = said[0]
    check(name.upper() == data.name(offset, 14), 'the report\'s file', '%s, %s' % (name, data.name(offset, 14)))
    # Carthag-Tuek, place 12: first name 2 ("Carthag"), last name 2 ("Tuek"); 456c.
    number = 0x2bc + ((2 - 1) << 4 | 1)
    m = re.match(r', then PO\\PO([0-9A-F]{3})I\.VOC', rest)
    check(bool(m) and 0x2bc <= int(m.group(1), 16) < 0x3bc, "the place's name is said after it",
          '%s, around %03X' % (rest, number))


def part_water(runner, data):
    script = ('wait 2000\nclick left 160 180      # Stilgar\nwait 1500\n' +
              'click left 160 163\nwait 800\n' * 3 +
              'wait 700\nclick left 160 171      # ACCEPT: "... Drink it if that\'s your will."\nwait 1500\n'
              'click left 160 80       # taps while he speaks do nothing\nclick left 160 163\nwait 2000\n'
              'checkpoint still\nwait 9000\ncheckpoint awake\nquit\n')
    run = runner.run('water', script, ['dune_cd_voice_mode=2', 'dune_rng_seed=1', 'dune_real_time=true',
                                       'dune_story_setup=voice-water'])
    lines = runner.log(run)
    paged = [v for v in voices(lines) if v[2].startswith('PF\\')][:3]
    offset = paged[0][0] if paged else None
    check(offset is not None and [v[2] for v in paged] == [data.name(offset, 5, page=k) for k in range(3)] and
          len(data.phrase(offset).split(b'\xfe')) == 3,
          'each of the three pages of a line has its own recording', str([v[2] for v in paged]))
    drinks = next((i for i, l in enumerate(lines) if l.startswith('Story: Paul drinks')), None)
    wakes = next((i for i, l in enumerate(lines) if l.startswith('Story: Paul comes to')), None)
    check(drinks is not None and wakes is not None, 'Paul drinks and comes to')
    if drinks is None or wakes is None:
        return
    between = lines[drinks:wakes]
    spoken = [l for l in between if re.match(r'Voice: PF\\', l)]
    check(len(spoken) == 1 and 'Voice: over' in between and not stops(between[between.index(spoken[0]):]),
          "he passes out after Stilgar's voice, which no tap cuts", str([l for l in between if 'Voice' in l]))


def part_stops(runner, data):
    run = runner.run('stops', 'wait 1000\nquit\n', ['dune_cd_voice_mode=2', 'dune_story_setup=voice-load'])
    why = [w for w, _, _ in stops(runner.log(run))]
    check(why == ['load', 'new game'], 'a load and a new game stop the voice', str(why))
    run = runner.run('quit', 'wait 1000\nclick left 160 180\nwait 600\nquit\n',
                     ['dune_cd_voice_mode=2', 'dune_real_time=true'])
    why = [w for w, _, _ in stops(runner.log(run))]
    check(why == ['game closed'], 'the end of the game stops the voice', str(why))
    # The narrator over the COMM room's signal is waited for (aba9 at 2814): the
    # panel's book and Paul's head (the globe) take no tap until he has said it.
    for what, tap, shown in (('book', '48 166', 'Book: opened'), ('map', '160 155', '(globe)')):
        run = runner.run(what, 'wait 3000\nclick left 160 171\nwait 600\nclick left %s\nwait 4000\nquit\n' % tap,
                         ['dune_cd_voice_mode=2', 'dune_rng_seed=1', 'dune_real_time=true', 'dune_story_setup=comm'])
        lines = runner.log(run)
        why = [w for w, _, _ in stops(lines)]
        check(why == [] and 'Voice: over' in lines and not any(shown in l for l in lines),
              'the narrator is not cut by a tap on the %s' % what, str(why))


def part_modes(runner, data):
    from PIL import Image, ImageChops
    script = 'wait 1500\nclick left 160 180\nwait 1500\ncheckpoint line\nquit\n'
    frames = {}
    for mode in (0, 1, 2):
        # The mouth held at its first code: the three pictures differ in the
        # words only, not in the moment each was taken.
        run = runner.run('mode%d' % mode, script, ['dune_cd_voice_mode=%d' % mode, 'dune_rng_seed=1',
                                                   'dune_real_time=true', 'dune_test_mouth_step=0'])
        check(len(voices(runner.log(run))) == 1, 'mode %d speaks the line' % mode)
        path = run / 'frames' / 'line.png'
        if not path.exists():
            check(False, 'mode %d draws' % mode)
            return
        frames[mode] = Image.open(path).convert('RGB').crop((0, 0, 320, 152))

    def box(a, b, area=(0, 0, 320, 152)):
        return ImageChops.difference(frames[a].crop(area), frames[b].crop(area)).getbbox()

    # The strip's line starts left of Paul's head, which only mode 0 lowers.
    foot = (0, 100, 140, 152)
    check(box(0, 2, foot) is not None and box(1, 2, foot) is None,
          'no text: nothing at the foot, where mode 0 has its strip', '%s, %s' % (box(0, 2, foot), box(1, 2, foot)))
    check(box(0, 2, (0, 0, 320, 100)) is None, 'and nothing else differs from mode 0', str(box(0, 2)))
    balloon = box(1, 2)
    check(balloon is not None and balloon[1] < 40 and balloon[2] > 200, 'mode 1 has a balloon', str(balloon))


def part_balloon(runner, data):
    """The CD's balloon in mode 1: the speaker's left edge from ds:22a8, the three rectangles of ds:2224.

    The original (CD 91ce, 8d8a-8f7f) takes the left edge from the table at
    ds:22a8 for the speaker (ds:47c4): Leto's is 96. The rectangles are the
    floppy's three: (96, 14, 192, 72), (96, 16, 200, 86) and (96, 8, 208, 97),
    as left, top, width, height. A page that fits none of them is said in the
    tallest box. The engine logs the box it chose; the capture bal-leto-1
    shows the second one for four lines.
    """
    script = 'wait 1500\nclick left 160 180\nwait 1500\ncheckpoint line\nquit\n'
    run = runner.run('balloon', script, ['dune_cd_voice_mode=1', 'dune_rng_seed=1', 'dune_real_time=true',
                                         'dune_test_mouth_step=0'])
    lines = runner.log(run)
    boxes = [l for l in lines if l.startswith('Balloon: CD box ')]
    check(len(boxes) == 1, 'mode 1 lays the CD balloon out by the descriptors', '%d line(s)' % len(boxes))
    if len(boxes) != 1:
        return
    m = re.match(r'Balloon: CD box \((\d+), (\d+)\) to \((\d+), (\d+)\), (\d+) lines, speaker (\d+)', boxes[0])
    check(m is not None, 'the balloon line has its box, lines and speaker', boxes[0])
    if m is None:
        return
    left, top, right, bottom, count, speaker = (int(g) for g in m.groups())
    check(speaker == 0 and left == 96, "Leto's left edge is the table's entry (ds:22a8[0] = 96)", boxes[0])
    # The three descriptors at (96, top) with their widths and heights.
    descriptors = {(96, 14, 288, 86), (96, 16, 296, 102), (96, 8, 304, 105)}
    check((left, top, right, bottom) in descriptors, 'the box is one of the three of ds:2224', boxes[0])
    check(count >= 2, 'the page keeps its lines in the box', boxes[0])
    # dune_rng_seed=1 pins the roll that picks the box (rand_masked, CD e3b7).
    check((left, top, right, bottom) == (96, 16, 296, 102), 'with seed 1 the second box holds the line',
          boxes[0])
    # The mode 0 and mode 2 pictures draw no balloon.
    for mode in (0, 2):
        run = runner.run('balloon%d' % mode, script, ['dune_cd_voice_mode=%d' % mode, 'dune_rng_seed=1',
                                                      'dune_real_time=true', 'dune_test_mouth_step=0'])
        check(not [l for l in runner.log(run) if l.startswith('Balloon: CD box ')], 'mode %d draws no balloon' % mode)


def part_tall(runner, data):
    """The CD draws every line of a page in one balloon (CD 8dbe-8dca, 8b66-8b78).

    The Fremen of Tuono-Tabr explain the stillsuit: the first page of the third
    line is nine lines in English, more than any balloon holds. The next tap
    goes to the line's second page and its own recording, not to a rest of the
    first page.
    """
    script = 'wait 1500\n' + 'click left 160 80\nwait 1200\n' * 4 + 'quit\n'
    run = runner.run('tall', script, ['dune_cd_voice_mode=1', 'dune_rng_seed=1',
                                      'dune_story_setup=voice-stillsuit'])
    lines = runner.log(run)
    tall = [i for i, l in enumerate(lines) if re.match(r'Balloon: CD box .*, ([9]|\d\d) lines', l)]
    check(bool(tall), 'the stillsuit page is longer than eight lines', str([l for l in lines if l.startswith('Balloon:')]))
    if not tall:
        return
    after = lines[tall[0] + 1:]
    taps = [i for i, l in enumerate(after) if l.startswith('Tap: conversation page')]
    said = [i for i, l in enumerate(after) if l.startswith('Voice: PO\\')]
    check(len(said) >= 2 and len([t for t in taps if t < said[1]]) == 1,
          'the tap after the tall balloon starts the next page\'s recording', str(after[:8]))


def part_starts(runner, data, floppy):
    cases = [
        ('english', runner.data, [], 'on', 2),
        ('french', runner.data, ['dune_language=2'], 'on', 0),
        ('english-subtitles', runner.data, ['subtitles=true'], 'on', 0),
        ('french-no-subtitles', runner.data, ['dune_language=2', 'subtitles=false'], 'on', 2),
        ('english-balloons', runner.data, ['subtitles=true', 'dune_speech_balloons=true'], 'on', 1),
        ('english-speech-mute', runner.data, ['speech_mute=true'], 'off', 0),
        ('english-mute', runner.data, ['mute=true'], 'off', 0),
        ('english-no-sound', runner.data, ['dune_no_sound=true'], 'off', 0),
        # Watched speedruns opt into player voice settings explicitly; other
        # scripted runs retain their silent deterministic default.
        ('english-speedrun-player', runner.data, ['dune_speedrun=campaign', 'dune_cd_voice_mode=player'], 'on', 2),
        ('english-speedrun-default', runner.data, ['dune_speedrun=campaign'], 'off', 0),
        # ScummVM's Speech volume at zero: no voice can be heard, so the words are shown.
        ('english-speech-volume-0', runner.data, ['speech_volume=0'], 'off', 0),
    ]
    if floppy:
        cases.append(('floppy', floppy, [], None, None))
    for name, folder, extra, on, mode in cases:
        # No script and no developer key: a player's first start. The game is
        # stopped once it stands in the throne room.
        run = runner.config('start-' + name, None, extra)
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
        with open(run / 'stdout.log', 'w') as stream:
            game = subprocess.Popen(runner.command(run, folder), cwd=run, env=env, stdout=stream,
                                    stderr=subprocess.STDOUT)
            lines = []
            deadline = time.time() + 60
            while time.time() < deadline and game.poll() is None:
                lines = runner.log(run)
                if any(l.startswith('Startup complete') for l in lines):
                    break
                time.sleep(0.5)
            lines = runner.log(run)
            game.kill()
            game.wait()
        got = [l for l in lines if l.startswith('Voice: voices')]
        if on is None:
            check(any(l.startswith('Startup complete') for l in lines) and not got, 'the floppy stays silent', str(got))
        else:
            check(got == ['Voice: voices %s, text mode %d' % (on, mode)],
                  'first start, %s: voices %s, mode %d' % (name, on, mode), str(got))


def part_cabin(runner, data):
    """The cabin keeps its own rows while its line is spoken and after it.

    CD d617 changes the first row of the talk menu (ds:1f7e) and draws it only
    while that menu is the current one. The Harkonnen-zone warning has a menu
    of its own (ds:1f9e): after the voice, row 1 is still IGNORE WARNING.
    """
    script = 'wait 8000\nkey ESC\nwait 150000\ncheckpoint after\nclick left 160 171\nwait 2000\nquit\n'
    run = runner.run('cabin', script, ['dune_cd_voice_mode=2', 'dune_rng_seed=1', 'dune_real_time=true',
                                       'dune_story_setup=hostile-zone-gurney'], timeout=300)
    lines = runner.log(run)
    check(any('companion 4: Watch out!' in l for l in lines) and 'Voice: over' in lines,
          'the warning is spoken in the cabin')
    check('Flight: IGNORE WARNING' in lines and 'Flight: CHANGE DESTINATION at the warning' not in lines,
          'after the voice the second row is still IGNORE WARNING', str([l for l in lines if l.startswith('Flight:')]))
    # flight-hostile is the engine's own dump of the menu as the warning opens it.
    opened, after = run / 'frames' / 'flight-hostile.png', run / 'frames' / 'after.png'
    if not opened.exists() or not after.exists():
        check(False, 'the cabin is drawn')
        return
    from PIL import Image, ImageChops
    rows = [Image.open(p).convert('RGB').crop((92, 160, 228, 200)) for p in (opened, after)]
    check(ImageChops.difference(*rows).getbbox() is None, 'the rows after the voice are the warning\'s own')


def part_sound(runner, data):
    try:
        import numpy as np
    except ImportError:
        print('SKIP cd voices: sound (no numpy)')
        return
    rate = 44100
    talk = 'wait 5000\nclick left 160 180\nwait 9000\nquit\n'
    idle = 'wait 14000\nquit\n'
    common = ['dune_cd_voice_mode=2', 'dune_real_time=true', 'output_rate=%d' % rate, 'music_volume=192']

    def samples(run):
        raw = run / 'audio.raw'
        if not raw.exists():
            return np.zeros(1)
        pcm = np.frombuffer(raw.read_bytes(), dtype='<i2').astype(np.float64)
        raw.unlink()
        return pcm[0::2]

    def said(run):
        names = [n for _, _, n, _ in voices(runner.log(run))]
        return names[0] if names else None

    def find(haystack, needle):
        """Where needle fits best, and the normalised correlation there."""
        if len(haystack) <= len(needle):
            return 0, 0.0
        size = 1
        while size < len(haystack) + len(needle):
            size *= 2
        places = len(haystack) - len(needle)
        spectrum = np.fft.rfft(haystack, size) * np.conj(np.fft.rfft(needle, size))
        corr = np.fft.irfft(spectrum, size)[:places]
        # Over the loudness of each stretch, or the loudest one would win.
        total = np.concatenate(([0.0], np.cumsum(haystack * haystack)))
        energy = total[len(needle):len(needle) + places] - total[:places]
        scale = np.sqrt(np.maximum(energy, 1.0)) * np.linalg.norm(needle)
        match = np.where(energy > 1e4, corr / scale, 0.0)
        at = int(np.argmax(match))
        return at, float(match[at])

    # 1. The voice alone: the recording is in what the mixer sent out.
    run = runner.run('sound-voice', talk, common, audio='disk')
    out = samples(run)
    name = said(run)
    check(name is not None, 'sound: the line is spoken')
    if name is None:
        return
    voc = data.files.load(name)
    offset, pcm = struct.unpack_from('<H', voc, 20)[0], b''
    while offset + 4 <= len(voc) and voc[offset]:
        size = int.from_bytes(voc[offset + 1:offset + 4], 'little')
        if voc[offset] == 1:
            pcm += bytes(voc[offset + 6:offset + 4 + size])
        offset += 4 + size
    wave = np.frombuffer(pcm, dtype=np.uint8).astype(np.float64) - 128
    wave = np.interp(np.arange(0, len(wave), 22222 / rate), np.arange(len(wave)), wave)
    second = wave[rate // 2:rate * 3 // 2]
    at, match = find(out, second)
    check(match > 0.9, 'sound: a second of %s is in the output' % name, 'correlation %.3f' % match)
    whole, match = find(out, wave)
    check(match > 0.9 and abs((at - rate // 2) - whole) < rate // 100, 'sound: the whole recording, once, in place',
          'correlation %.3f' % match)

    # 2. The music alone, without and with a voice that is turned down to 0.
    control = samples(runner.run('sound-idle', idle, common, music=True, audio='disk'))
    run = runner.run('sound-duck', talk, common + ['dune_voice_level=0'], music=True, audio='disk')
    duck = samples(run)
    if min(len(control), len(duck)) < 12 * rate:
        check(False, 'sound: music in both runs', '%d, %d samples' % (len(control), len(duck)))
        return
    # The two runs start a little apart; line the songs up on the music before the talk.
    needle = int(2.5 * rate)
    at, match = find(control[:9 * rate], duck[needle:4 * rate])
    shift = at - needle
    check(match > 0.9, 'sound: the same music in both runs', 'correlation %.3f' % match)

    def sounding(wave):
        """Where the recording ends: the disk driver goes on with silence once the game has quit."""
        loud = np.nonzero(np.abs(wave) > 16)[0]
        return int(loud[-1]) if len(loud) else 0

    end = min(sounding(duck), sounding(control) - shift) - rate // 2
    window = rate // 10
    ratio = []
    for start in range(max(rate, -shift), end - window, window):
        a, b = duck[start:start + window], control[start + shift:start + shift + window]
        level = np.sqrt(np.mean(b * b))
        ratio.append((start / rate, np.sqrt(np.mean(a * a)) / level if level > 50 else None))
    low = [t for t, r in ratio if r is not None and r < 0.6]
    check(bool(low), 'sound: the music goes down under the voice')
    if not low:
        return
    before = np.median([r for t, r in ratio if r is not None and t < low[0] - 0.3])
    during = np.median([r for t, r in ratio if r is not None and low[0] + 0.3 < t < low[-1] - 0.3])
    after = [r for t, r in ratio if r is not None and t > low[-1] + 1.0]
    after = np.median(after) if after else 0
    print('     music against itself: before %.2f, during %.2f (%.1f dB), after %.2f; low for %.1f s' %
          (before, during, 20 * np.log10(during), after, low[-1] - low[0]))
    check(0.9 < before < 1.1 and 0.9 < after < 1.1 and 0.2 < during < 0.5,
          'sound: about 9 dB down while the voice sounds, and back after it')


PARTS = ['count', 'talk', 'takes', 'orders', 'message', 'water', 'stops', 'modes', 'balloon', 'tall', 'starts', 'cabin', 'sound']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', required=True, help='the folder with the CD files')
    parser.add_argument('--floppy', help='the floppy folder, for the silent start')
    parser.add_argument('--only', nargs='+', choices=PARTS)
    args = parser.parse_args()
    engine, out, folder = Path(args.engine).resolve(), Path(args.output).resolve(), Path(args.data).resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = Data(folder)
    runner = Runner(engine, out, folder)
    for part in args.only or PARTS:
        try:
            if part == 'starts':
                part_starts(runner, data, Path(args.floppy).resolve() if args.floppy else None)
            else:
                globals()['part_' + part](runner, data)
        except Exception as error:  # a part that cannot run is a failure, not a stop
            check(False, '%s runs' % part, '%s: %s' % (type(error).__name__, error))
    print('cd voices: %s' % ('%d check(s) failed' % len(FAILED) if FAILED else 'all passed'))
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
