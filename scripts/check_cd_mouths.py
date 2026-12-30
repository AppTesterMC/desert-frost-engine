#!/usr/bin/env python3
"""check_cd_mouths.py ENGINE OUTPUT --data CD_FOLDER [--only PART ...]

The DOS CD's mouths, which move with the voices, run headless with the SDL
dummy driver. The check composes every expected picture itself from DUNE.DAT
(the sheet, the codes of the recording) and from DNCDPRG.EXE (the speaker's
rectangle at ds:27fa, the popup's head anchors at ds:22b9). Parts:

  count     every mouth code of every recording has a frame on its speaker's
            sheet (all files of DUNE.DAT, and dune_test_voices in the engine)
  named     the Duke: after chosen steps of the stream, the next line, " WHAT ? "
  fremen    a Fremen met in a sietch, by taps from a new game
  smuggler  the smuggler of Tuono-Pyons (the second of his six faces)
  popup     the troop popup's head: a third face, and the captain's when the
            troop is a prisoner
  idle      an idle movement during a voice stops above the mouth, but for the
            Baron
  below     a movement that lies wholly below the mouth's row draws nothing (Duncan)
  duncan    Duncan's voiced talk in a staged COMM room, without a forced frame
  end       the game's own clock: each code at its step, and the last one stays
  off       with voices off no mouth is drawn

The game files are the user's own; nothing of them is stored.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_dat  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FAILED = []
# Portrait 0..16: the speakers 0..12, the smugglers, the three Fremen heads.
SHEETS = ['LETO', 'JESS', 'HAWA', 'IDAH', 'GURN', 'STIL', 'KYNE', 'CHAN', 'HARA', 'BARO', 'FEYD', 'EMPR', 'HARK',
          'SMUG', 'FRM1', 'FRM2', 'FRM3']
DATA_SEGMENT = 0xf6b0  # in DNCDPRG.EXE


def check(ok, name, detail=''):
    print('%s cd mouths: %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok or not detail else ' (%s)' % detail),
          flush=True)
    if not ok:
        FAILED.append(name)


# ---- the game's data, read here by itself ----------------------------------------

def word(data, offset):
    return struct.unpack_from('<H', data, offset)[0]


class Sheet:
    """A talking sheet: palette, sprites and its animation block."""

    def __init__(self, data):
        self.d = data
        self.pal = {}
        end = word(data, 0)
        p = 2
        while p + 2 <= end:
            start, count = data[p], data[p + 1]
            p += 2
            if start == 0xff and count == 0xff:
                break
            if start == 0 and count == 1:
                p += 3
                continue
            for i in range(count):
                self.pal[start + i] = tuple((data[p + k] & 0x3f) << 2 for k in range(3))
                p += 3
        self.base = end
        for i in range(word(data, end) // 2):
            a = end + word(data, end + 2 * i)
            if a + 2 <= len(data) and word(data, a) == 0:
                break
        size = word(data, a + 2)
        self.origin = (word(data, a + 4), word(data, a + 6))
        table = a + 14
        self.groups = []
        for i in range(word(data, table) // 2):
            p = table + word(data, table + 2 * i)
            group = []
            while p < a + size and data[p]:
                group.append((data[p] - 1, data[p + 1], data[p + 2]))
                p += 3
            self.groups.append(group)
        toc = a + 14 + word(data, a + 12) - 2
        self.sets = []
        for i in range(word(data, toc) // 2):
            p = toc + word(data, toc + 2 * i)
            frames, frame = [], []
            while p < len(data) and data[p] != 0xff:
                if data[p]:
                    frame.append(data[p] - 2)
                else:
                    frames.append(frame)
                    frame = []
                p += 1
            if frame:
                frames.append(frame)
            self.sets.append(frames)
        self.cache = {}

    def sprite(self, index):
        """(width, height, {(x, y): colour index}) of one sprite."""
        if index in self.cache:
            return self.cache[index]
        d = self.d
        p = self.base + word(d, self.base + 2 * index)
        low, high, height, offset = d[p:p + 4]
        p += 4
        width = low | ((high & 1) << 8)
        eight = offset >= 254
        pitch = width if eight else 2 * ((width + 3) // 4)
        if high & 0x80:
            rows = bytearray()
            for _ in range(height):
                line = bytearray()
                while len(line) < pitch:
                    c = d[p]
                    p += 1
                    if c & 0x80:
                        line += bytes([d[p]]) * (257 - c)
                        p += 1
                    else:
                        line += d[p:p + c + 1]
                        p += c + 1
                rows += line[:pitch]
        else:
            rows = d[p:p + pitch * height]
        pixels = {}
        for y in range(height):
            row = rows[y * pitch:(y + 1) * pitch]
            for x in range(width):
                if eight:
                    if row[x] or offset != 255:
                        pixels[(x, y)] = row[x]
                else:
                    v = (row[x // 2] >> 4) if x & 1 else (row[x // 2] & 15)
                    if v:
                        pixels[(x, y)] = v + offset
        self.cache[index] = (width, height, pixels)
        return self.cache[index]

    def parts(self, animation, frame):
        """The sprites of a frame in draw order: (sprite, x, y)."""
        return [(image, self.origin[0] + x, self.origin[1] + y)
                for group in self.sets[animation][frame] for image, x, y in self.groups[group]]

    def paint(self, layer, parts, clip=None):
        for image, left, top in parts:
            for (x, y), v in self.sprite(image)[2].items():
                at = (left + x, top + y)
                if clip is None or (clip[0] <= at[0] < clip[2] and clip[1] <= at[1] < clip[3]):
                    layer[at] = v

    def mouth(self, layer, frame, clip):
        self.paint(layer, self.parts(len(self.sets) - 1, frame), clip)

    def redraw(self, layer, animation, frame, last, bottom):
        """An idle picture over @layer, above row @bottom only (9c2d, 9c79)."""
        now = self.parts(animation, frame)
        differ = [a for a in last if a not in now] + [a for a in now if a not in last]
        boxes = [(x, y, x + self.sprite(i)[0], y + self.sprite(i)[1]) for i, x, y in differ]
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
               min(max(b[3] for b in boxes), bottom, 0x98))
        for at in [at for at in layer if box[0] <= at[0] < box[2] and box[1] <= at[1] < box[3]]:
            del layer[at]
        self.paint(layer, now, box)
        return box


def mouth_frame(portrait, variant, code):
    return code if not variant else code + (5 if portrait == 13 else 4) * (variant - 1)


def voc_codes(data):
    """The mouth codes of a recording: block 5, two bytes, then up to 0xff."""
    at = word(data, 20)
    while at + 4 <= len(data) and data[at]:
        size = int.from_bytes(data[at + 1:at + 4], 'little')
        if data[at] == 5:
            body = data[at + 4:at + 4 + size]
            end = body.find(b'\xff', 2)
            return list(body[2:end if end >= 0 else len(body)])
        at += 4 + size
    return []


class Data:
    def __init__(self, folder):
        self.dat = dune_dat.Dat(str(folder / 'DUNE.DAT'))
        self.program = (folder / 'DNCDPRG.EXE').read_bytes()
        self.sheets = {}

    def sheet(self, portrait):
        if portrait not in self.sheets:
            self.sheets[portrait] = Sheet(self.dat.load(SHEETS[portrait] + '.HSQ'))
        return self.sheets[portrait]

    def codes(self, name):
        return voc_codes(self.dat.raw(name))

    def mouth_rect(self, portrait):
        """(as in the table, moved to the sheet's origin)."""
        rect = struct.unpack_from('<4H', self.program, DATA_SEGMENT + 0x27fa + 8 * portrait)
        ox, oy = self.sheet(portrait).origin
        return rect, (rect[0] + ox, rect[1] + oy, rect[2] + ox, rect[3] + oy)

    def anchor(self, head):
        return struct.unpack_from('<2H', self.program, DATA_SEGMENT + 0x22b9 + 4 * head)


class Face:
    """The expected face: the rest frame, then what the voices draw over it."""

    def __init__(self, data, portrait, variant, animation):
        self.sheet, self.portrait, self.variant = data.sheet(portrait), portrait, variant
        self.table, self.rect = data.mouth_rect(portrait)
        self.layer = {}
        self.sheet.paint(self.layer, self.sheet.parts(animation, 0))
        self.rest = dict(self.layer)

    def say(self, codes, clip=None):
        last = None
        for code in codes:
            if code != last:
                self.sheet.mouth(self.layer, mouth_frame(self.portrait, self.variant, code), clip or self.rect)
            last = code

    def view(self, rect=None):
        x0, y0, x1, y1 = rect or self.rect
        return {at: v for at, v in self.layer.items() if x0 <= at[0] < x1 and y0 <= at[1] < min(y1, 152)}


def differences(picture, expected, palette, at=(0, 0)):
    """(pixels of @expected that the picture does not show, pixels compared)."""
    other, bad = {}, 0
    for (x, y), v in expected.items():
        rgb = picture.getpixel((x + at[0], y + at[1]))
        want = palette.get(v) or other.setdefault(v, rgb)
        bad += rgb != want
    return bad, len(expected)


def picture(run, name):
    from PIL import Image
    path = run / 'frames' / (name + '.png')
    return Image.open(path).convert('RGB') if path.exists() else None


def shows(run, name, face, what, rect=None):
    image = picture(run, name)
    if image is None:
        check(False, what, 'no picture %s' % name)
        return
    bad, total = differences(image, face.view(rect), face.sheet.pal)
    check(total > 200 and not bad, what, '%d of %d pixels differ' % (bad, total))


# ---- runs -----------------------------------------------------------------------

class Runner:
    def __init__(self, engine, out, folder):
        self.engine, self.out, self.folder = engine, out, folder

    def run(self, name, script, extra=(), timeout=240):
        run = self.out / name
        shutil.rmtree(run, ignore_errors=True)
        (run / 'saves').mkdir(parents=True)
        (run / 'frames').mkdir()
        (run / 'input.script').write_text(script)
        lines = ['[scummvm]', 'savepath=%s' % (run / 'saves'), 'dune_input=%s' % (run / 'input.script'),
                 'dune_checkpoint_dir=%s' % (run / 'frames'), 'dune_floppy_start=99', 'dune_intro_start=99',
                 'dune_skip_cd_story=1', 'dune_no_music=1', 'dune_rng_seed=1'] + list(extra)
        (run / 'engine.ini').write_text('\n'.join(lines) + '\n')
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
        env.setdefault('SDL_RENDER_DRIVER', 'software')
        command = [str(self.engine), '-c', str(run / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                   '--path=%s' % self.folder, 'dune']
        with open(run / 'stdout.log', 'w') as stream:
            try:
                result = subprocess.run(command, cwd=run, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
                check(result.returncode == 0, '%s: engine exits successfully' % name,
                      'exit code %d' % result.returncode)
            except subprocess.TimeoutExpired:
                check(False, '%s: the run ends' % name)
        return run


def log(run):
    path = run / 'saves' / 'dune-ios.log'
    return path.read_text(errors='replace').splitlines() if path.exists() else []


def voices(lines, from_taps=False):
    """The files spoken, in order; with @from_taps only those after the first tap."""
    if from_taps:
        first = next((i for i, l in enumerate(lines) if re.match(r'Script line \d+: click', l)), len(lines))
        lines = lines[first:]
    return [m.group(1) for m in (re.match(r'Voice: (P\w\\\w+\.VOC), \d+ ms', l) for l in lines) if m]


VOICES = 'dune_cd_voice_mode=2'
DUKE = '''wait 1500
click left 160 180
wait 1500
checkpoint first
click left 160 163
wait 1500
checkpoint second
click left 160 179
wait 1500
checkpoint again
quit
'''


# ---- the parts ------------------------------------------------------------------

def part_count(runner, data):
    streams, without, folders = 0, [], {}
    for name in sorted(data.dat.entries):
        m = re.match(r'P([A-Z])\\.*\.VOC$', name)
        if not m:
            continue
        codes = data.codes(name)
        if not codes:
            continue
        streams += 1
        # The captain's two lines lie in the Fremen's folder (a6cc, a71f).
        letter = ord(m.group(1)) - ord('A')
        portraits = [12] if re.match(r'PO\\PO02[CD]', name) else [14, 15, 16] if letter == 14 else [letter]
        for portrait in portraits:
            if portrait > 16:
                without.append(name)
                continue
            sheet = data.sheet(portrait)
            faces = {13: 6, 14: 15, 15: 17, 16: 17}.get(portrait)
            frames = len([f for f in sheet.sets[-1] if f])
            for variant in range(1, faces + 1) if faces else [0]:
                if any(mouth_frame(portrait, variant, c) >= frames for c in set(codes)):
                    without.append('%s on %s face %d' % (name, SHEETS[portrait], variant))
        folders[letter] = folders.get(letter, 0) + 1
    check(streams > 1000 and not without, 'every code of %d recordings has a frame' % streams,
          ', '.join(without[:4]))
    run = runner.run('count', 'wait 500\nquit\n', ['dune_test_voices=1'])
    line = [l for l in log(run) if l.startswith('Mouths: 17')]
    check(bool(line) and line[0].startswith('Mouths: 17 sheet(s)') and line[0].endswith(' 0 code(s) without a frame'),
          "the engine's own count over DIALOGUE", str(line))


def part_named(runner, data):
    for step in (0, 9, 45, 9999):
        run = runner.run('duke-%d' % step, DUKE, [VOICES, 'dune_test_mouth_step=%d' % step])
        files = voices(log(run))
        if len(files) != 3 or files[1] != files[2]:
            check(False, 'named, step %d: the three lines are spoken' % step, str(files))
            continue
        face = Face(data, 0, 0, 4)
        for name, file, what in zip(('first', 'second', 'again'), files, ('the line', 'the next line', '" WHAT ? "')):
            codes = data.codes(file)[:step + 1]
            face.say(codes)
            shows(run, name, face, 'the Duke, %s after step %s of %s' % (what, 'the last' if step > 999 else step, file))
        if step == 0:
            check(face.view() != {at: v for at, v in face.rest.items() if at in face.view()},
                  'the expected mouth differs from the closed one')


def sietch_script():
    """From a new game into Carthag-Tuek, as the follower-talk walk goes."""
    lines = (REPO / 'tests/regression/cd-room-commands-follower-talk.script').read_text().splitlines()
    start = lines.index('wait 8000')
    end = next(i for i, l in enumerate(lines) if l.startswith('click left 275 164'))
    return '\n'.join(lines[start:end + 1]) + '''
wait 4000
click left 160 187
wait 2500
checkpoint first
click left 160 163
wait 2500
checkpoint second
quit
'''


def part_fremen(runner, data):
    run = runner.run('fremen', sietch_script(),
                     [VOICES, 'dune_room_rotations=8,6,2,7', 'dune_test_mouth_step=60'])
    files = voices(log(run), True)
    files = [f for f in files if f.startswith('PO\\')]
    if len(files) != 2:
        check(False, 'fremen: two lines are spoken', str(voices(log(run), True)))
        return
    # Troop 1 of Carthag-Tuek: head FRM2, its first face.
    face = Face(data, 15, 1, 0)
    for name, file in zip(('first', 'second'), files):
        face.say(data.codes(file)[:61])
        check(face.view() != {at: v for at, v in face.rest.items() if at in face.view()},
              'a Fremen: the expected mouth is open at step 60 of %s' % file)
        shows(run, name, face, 'a Fremen in his sietch, %s after step 60' % file)


def part_smuggler(runner, data):
    script = 'wait 2000\nclick left 160 187\nwait 1500\ncheckpoint first\nclick left 160 163\nwait 1500\n' \
             'checkpoint second\nquit\n'
    run = runner.run('smuggler', script, [VOICES, 'dune_story_setup=smugglers', 'dune_test_mouth_step=40'])
    files = [f for f in voices(log(run), True) if f.startswith('PN\\')]
    if len(files) != 2:
        check(False, 'smuggler: two lines are spoken', str(voices(log(run), True)))
        return
    face = Face(data, 13, 2, 1)
    for name, file in zip(('first', 'second'), files):
        face.say(data.codes(file)[:41])
        check(face.view() != {at: v for at, v in face.rest.items() if at in face.view()},
              'the smuggler: the expected mouth is open at step 40 of %s' % file)
        shows(run, name, face, 'the smuggler of Tuono-Pyons, %s after step 40' % file)


def head_shows(run, data, face, head, what):
    """The popup's 59x59 head box: the face from the head's anchor on."""
    image = picture(run, 'popup')
    if image is None:
        check(False, what, 'no picture of the popup')
        return
    ax, ay = data.anchor(head)
    crop = {(x - ax, y - ay): v for (x, y), v in face.layer.items() if ax <= x < ax + 59 and ay <= y < ay + 59}
    # The box lies at the popup's top left, and the popup where the troop is:
    # it is found by some of the head's own colours, then compared whole.
    own = [(at, face.sheet.pal[v]) for at, v in sorted(crop.items()) if v in face.sheet.pal]
    samples = own[::max(1, len(own) // 24)]
    boxes = [(bx, by) for bx in range(0, 320 - 59) for by in range(0, 152 - 59)
             if sum(image.getpixel((bx + x, by + y)) == rgb for (x, y), rgb in samples) > len(samples) * 3 // 4]
    best = min([differences(image, crop, face.sheet.pal, at)[0] for at in boxes], default=len(crop))
    check(len(crop) > 500 and not best, what, '%d of %d pixels differ' % (best, len(crop)))


def part_popup(runner, data):
    script = 'wait 3000\ncheckpoint popup\nquit\n'
    everywhere = (0, 0, 320, 200)
    # Troop 8: head FRM3 (8 % 3 = 2), its third face (8 / 3 = 2).
    for step in (0, 40, 9999):
        run = runner.run('troop8-%d' % step, script,
                         [VOICES, 'dune_story_setup=voice-contact', 'dune_test_troop=8', 'dune_test_mouth_step=%d' % step])
        files = voices(log(run))
        if not files:
            check(False, 'popup, step %d: the contact line is spoken' % step)
            continue
        codes = data.codes(files[0])[:step + 1]
        face = Face(data, 16, 3, 2)
        face.say(codes, everywhere)
        head_shows(run, data, face, 2, 'the popup head of troop 8 after step %s of %s' %
                   ('the last' if step > 999 else step, files[0]))
    first, third = Face(data, 16, 1, 0), Face(data, 16, 3, 2)
    for face in (first, third):
        face.say([0], everywhere)
    check(first.layer != third.layer, 'the expected third face differs from the first')
    for step in (0, 20, 9999):
        run = runner.run('captive-%d' % step, script,
                         [VOICES, 'dune_story_setup=voice-captive', 'dune_test_mouth_step=%d' % step])
        files = voices(log(run))
        if not files:
            check(False, 'popup, captive, step %d: the line is spoken' % step)
            continue
        face = Face(data, 12, 0, 0)
        face.say(data.codes(files[0])[:step + 1], everywhere)
        head_shows(run, data, face, 3, "the captain's head for a prisoner, after step %s of %s" %
                   ('the last' if step > 999 else step, files[0]))
    # CD 7a6a: the head follows the troop's state (occupation bit 0x20), so a
    # prisoner shows the captain with no voice too: speech muted, rest face.
    run = runner.run('captive-silent', script, [VOICES, 'speech_mute=true', 'dune_story_setup=voice-captive'])
    check(not voices(log(run)), 'popup, captive, muted: no line is spoken')
    silent = Face(data, 12, 0, 0)
    silent.say([], everywhere)
    head_shows(run, data, silent, 3, "the captain's head for a prisoner with no voice (the rest face)")
    # CD 7a72-7a80 and 5d36: not at a fortress with status bit 8 and no battle.
    run = runner.run('captive-fort', script, [VOICES, 'speech_mute=true', 'dune_story_setup=voice-captive',
                                              'dune_test_fortress=1'])
    fremen = Face(data, 15, 1, 0)
    fremen.say([], everywhere)
    head_shows(run, data, fremen, 1, "the Fremen's head for a prisoner at a fortress with status bit 8")
    # A sietch is Atreides to 5d36: the Fremen's head there too.
    run = runner.run('captive-sietch', script, [VOICES, 'speech_mute=true', 'dune_story_setup=voice-captive',
                                                'dune_test_sietch=1'])
    fremen = Face(data, 15, 1, 0)
    fremen.say([], everywhere)
    head_shows(run, data, fremen, 1, "the Fremen's head for a prisoner at a sietch")


def part_idle(runner, data):
    script = 'wait 3000\ncheckpoint talk\nquit\n'
    # Hawat's frame 35 changes rows below the mouth's top; the Baron's mouth is
    # not kept clear (9c94).
    for person, frame, kept, who in ((2, 35, True, 'Hawat'), (9, 27, False, 'the Baron')):
        run = runner.run('idle-%d' % person, script,
                         [VOICES, 'dune_story_setup=voice-talk', 'dune_test_person=%d' % person,
                          'dune_test_face_idle=%d' % frame])
        files = voices(log(run))
        if not files:
            check(False, 'idle, %s: a line is spoken' % who)
            continue
        face = Face(data, person, 0, 4)
        face.say(data.codes(files[0]))
        mouth_only = dict(face.layer)
        other = dict(face.layer)
        free = face.sheet.redraw(other, 4, frame, face.sheet.parts(4, 0), 200)
        box = face.sheet.redraw(face.layer, 4, frame, face.sheet.parts(4, 0), face.table[1] if kept else 200)
        area = (min(free[0], face.rect[0]), min(free[1], face.rect[1]), max(free[2], face.rect[2]),
                max(free[3], face.rect[3]))
        check(other != face.layer if kept else face.layer != mouth_only,
              'idle, %s: the frame chosen tells the two rules apart' % who)
        shows(run, 'talk', face, 'idle movement during a voice, %s (rows %d-%d redrawn)' % (who, box[1], box[3]), area)


def part_below(runner, data):
    """Movements that change nothing above the mouth's row: nothing is drawn, and the talk goes on."""
    for person, animation, who in ((3, 4, 'Duncan'),):
        sheet, top = data.sheet(person), data.mouth_rect(person)[0][1]
        rest = sheet.parts(animation, 0)
        frame = 0
        for frame in range(1, len(sheet.sets[animation])):
            now = sheet.parts(animation, frame)
            differ = [a for a in rest if a not in now] + [a for a in now if a not in rest]
            if differ and min(y for _, _, y in differ) > top:
                break
        else:
            check(False, 'below, %s: a movement wholly below the mouth is found' % who)
            continue
        run = runner.run('below-%d' % person, 'wait 3000\ncheckpoint talk\nquit\n',
                         [VOICES, 'dune_story_setup=voice-talk', 'dune_test_person=%d' % person,
                          'dune_test_face_idle=%d' % frame])
        lines = log(run)
        text = lines if isinstance(lines, str) else '\n'.join(lines)
        found = 'idle frame %d of set %d draws nothing above row %d' % (frame, animation, top) in text
        check(found and 'checkpoint talk' in text,
              'below, %s: movement %d draws nothing and the talk goes on' % (who, frame),
              'no such line' if not found else 'the talk stopped')


def duncan_talk_complete(lines):
    markers = ('Conversation: character 3, list 0', 'Dialogue: entry 1230, condition 161',
               r'Voice: PD\PD010I.VOC', 'checkpoint duncan-voice',
               'click left 160 80', 'Dialogue: entry 1250, condition 163', r'Voice: PD\PD015I.VOC',
               'checkpoint duncan-next')
    positions = []
    for marker in markers:
        after = positions[-1] + 1 if positions else 0
        match = next((i for i in range(after, len(lines)) if marker in lines[i]), None)
        if match is None:
            return False
        positions.append(match)
    return not any('Conversation: over' in line or line.startswith('Conversation: character ')
                   for line in lines[positions[0] + 1:positions[-1]])


def part_duncan(runner, data):
    # A staged COMM room, but ordinary clicks and the normal voice/idle clock:
    # no test key selects the face frame. This is not a new-game campaign.
    script = ('wait 15000\nclick left 160 195\nwait 10000\ncheckpoint duncan-voice\n'
              'click left 160 80\nwait 3000\ncheckpoint duncan-next\nquit\n')
    run = runner.run('duncan-comm', script, [VOICES, 'dune_rng_seed=1', 'dune_real_time=true',
                                              'dune_story_setup=comm'])
    lines = log(run)
    check(duncan_talk_complete(lines),
          'Duncan: normal voice and dialogue continue in the staged COMM room')


def part_end(runner, data):
    script = 'wait 1500\nclick left 160 180\nwait 700\ncheckpoint speaking\nwait 5000\ncheckpoint over\nquit\n'
    run = runner.run('end', script, [VOICES, 'dune_real_time=true'])
    lines = log(run)
    files = voices(lines)
    if len(files) != 1:
        check(False, 'end: one line is spoken', str(files))
        return
    stream = data.codes(files[0])
    drawn, steps, early = [], [], None
    for line in lines:
        m = re.match(r'Mouth: code (\d+), frame (\d+), step (\d+)$', line)
        if m:
            drawn.append(int(m.group(1)))
            steps.append(int(m.group(3)))
        if line.endswith('checkpoint speaking'):
            early = list(drawn)
    check(len(drawn) > 10 and all(a < b for a, b in zip(steps, steps[1:])) and
          all(s < len(stream) and stream[s] == c for s, c in zip(steps, drawn)),
          'on the clock each code drawn is the one of its step', '%d drawn' % len(drawn))
    check(bool(drawn) and drawn[-1] == stream[-1] and 'Voice: over' in lines, 'the last code is drawn and the voice ends',
          str(drawn[-3:]))
    face = Face(data, 0, 0, 4)
    face.say(early or stream[:1])
    shows(run, 'speaking', face, 'the picture while the Duke speaks')
    face = Face(data, 0, 0, 4)
    face.say(drawn or stream)
    check(face.view() != {at: v for at, v in face.rest.items() if at in face.view()},
          'the last mouth differs from the closed one')
    shows(run, 'over', face, 'the picture after the voice keeps the last mouth')


def part_off(runner, data):
    run = runner.run('off', DUKE, [VOICES, 'speech_mute=true'])
    lines = log(run)
    check(any(l.startswith('Voice: voices off') for l in lines) and not voices(lines) and
          not any(l.startswith('Mouth:') for l in lines) and any(l.startswith('Dialogue: entry') for l in lines),
          'with voices off the lines are read and no mouth is drawn')


PARTS = ['count', 'named', 'fremen', 'smuggler', 'popup', 'idle', 'below', 'duncan', 'end', 'off']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', required=True, help='the folder with the CD files')
    parser.add_argument('--only', nargs='+', choices=PARTS)
    args = parser.parse_args()
    engine, out, folder = Path(args.engine).resolve(), Path(args.output).resolve(), Path(args.data).resolve()
    out.mkdir(parents=True, exist_ok=False)
    data = Data(folder)
    runner = Runner(engine, out, folder)
    for part in args.only or PARTS:
        try:
            globals()['part_' + part](runner, data)
        except Exception as error:  # a part that cannot run is a failure, not a stop
            check(False, '%s runs' % part, '%s: %s' % (type(error).__name__, error))
    print('cd mouths: %s' % ('%d check(s) failed' % len(FAILED) if FAILED else 'all passed'))
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
