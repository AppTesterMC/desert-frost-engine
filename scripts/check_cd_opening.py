#!/usr/bin/env python3
"""check_cd_opening.py ENGINE OUTPUT --data CD_FOLDER [--only PART ...]

The DOS CD's opening (48 scenes, the credits, eight cards, the arrival), run
headless with the SDL dummy drivers, two engines at a time. dune_opening_speed
runs its clock and its music faster; the times in the log are its own.
Parts:

  music     a whole round with the songs: the scenes in order, each at its cue,
            and the start of the second round
  silent    the same without music: the tick counts rule
  tap       a key ends the opening, another the credits; the eight cards stand
            their time with the narrator's voice and their text; then the
            arrival and the throne room of a new game
  taps      a click ends a card; Shift does nothing
  french    the cards' text follows the game's language
  esc       Escape goes to the throne room at once, from the opening, the
            credits and a card (0309 and 021c: je to 0292)
  touch     the right button is a click on a touch screen (a long press on
            Android, two fingers): only Escape from the keyboard skips
  stall     a music driver that stops in the credits gets its song back in the cards
  quit      quitting ends every wait, in a scene and in the credits
  files     missing and damaged files: their scenes are passed over

The game files are the user's own; nothing of them is stored.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import threading
import time

# cs:0337: the cue waited for after the picture is prepared (or before it), and
# the ticks that stand for the scene without music.
CUES = [0, 0, 0, 0x6f, 0xa8, 0, 0, 0, 0, 0x90, 0x10c, 0, 0x14e, 0x24e, 0x258, 0x262, 0x2cf, 0x330, 0x344,
        0x34e, 0x4c0, 0x4d0, 0x510, 0x550, 0x58f, 0x5ae, 0x5f0, 0x614, 0x61e, 0x64c, 0x6c8, 0x6ee, 0x6fe,
        0x70e, 0x72e, 0x73e, 0x74e, 0x76e, 0x77e, 0x7af, 0x7ce, 0x7dc, 0x81c, 0x83e, 0x84e, 0x85e, 0x85e, 0x8e0]
TICKS = [1, 1, 1, 1, 1, 1, 1, 1, 0x190, 0x190, 1, 0x4b0, 0x1900, 0x85, 0x85, 0x258, 0x258, 0xc8, 0x85, 0x2648,
         0x85, 0x258, 0x258, 0x258, 0x320, 0x258, 0x258, 0x32, 0x7d0, 0xc80, 0x190, 0x190, 0x190, 0x190, 0x190,
         0x190, 0x190, 0x190, 0x4b0, 0x3e8, 0x190, 1, 0x190, 0x190, 0xc8, 1, 0x190, 1]

FAILED = []
LOCK = threading.Lock()


def check(ok, name, detail=''):
    with LOCK:
        print('%s cd opening: %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok or not detail else ' (%s)' % detail),
              flush=True)
        if not ok:
            FAILED.append(name)


class Runner:
    def __init__(self, engine, out, data):
        self.engine, self.out, self.data = engine, out, data

    def start(self, name, script=None, extra=(), speed=8, data=None, opening=True):
        run = self.out / name
        shutil.rmtree(run, ignore_errors=True)
        (run / 'saves').mkdir(parents=True)
        (run / 'frames').mkdir()
        lines = ['[scummvm]', 'savepath=%s' % (run / 'saves'), 'dune_checkpoint_dir=%s' % (run / 'frames'),
                 'dune_rng_seed=1', 'dune_real_time=true']
        if opening:
            lines += ['dune_cd_opening=1', 'dune_opening_speed=%d' % speed]
        else:
            lines += ['dune_intro_start=99', 'dune_skip_cd_story=1']
        if script is not None:
            (run / 'input.script').write_text(script)
            lines.append('dune_input=%s' % (run / 'input.script'))
        lines += list(extra)
        (run / 'engine.ini').write_text('\n'.join(lines) + '\n')
        command = [str(self.engine), '-c', str(run / 'engine.ini'), '--gfx-mode=surface', '--no-fullscreen',
                   '--path=%s' % (data or self.data), 'dune']
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
        with open(run / 'stdout.log', 'w') as stream:
            process = subprocess.Popen(command, cwd=run, env=env, stdout=stream, stderr=subprocess.STDOUT)
        return run, process

    def run(self, name, script, timeout=90, **options):
        """A run whose script ends it."""
        run, process = self.start(name, script, **options)
        began = time.time()
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            check(False, '%s: the run ends by itself' % name)
        return run, time.time() - began

    def until(self, name, wanted, timeout=150, **options):
        """A run stopped when its log holds the line @wanted."""
        run, process = self.start(name, **options)
        began = time.time()
        while process.poll() is None and time.time() - began < timeout:
            if any(re.search(wanted, line) for line in log(run)):
                break
            time.sleep(0.5)
        alive = process.poll() is None
        process.kill()
        process.wait()
        check(alive and time.time() - began < timeout, '%s: the run reaches "%s"' % (name, wanted),
              (log(run) or ['no log'])[-1])
        return run


def log(run):
    path = run / 'saves' / 'dune-ios.log'
    return path.read_text(errors='replace').splitlines() if path.exists() else []


def scenes(lines):
    """(scene, ms, song, cue) of the first round."""
    out = []
    for line in lines:
        m = re.match(r'Opening: scene (\d+) at (\d+) ms \(song (\d+) at (\w+)\)', line)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4), 16)))
        if line.startswith('Opening: round '):
            break
    return out


def index(lines, pattern, after=0):
    for i in range(after, len(lines)):
        if re.search(pattern, lines[i]):
            return i
    return -1


def chunks(path):
    """The pixels of a PNG written by the engine, as rows of RGB."""
    import zlib
    data = path.read_bytes()
    pos, packed, width, height = 8, b'', 0, 0
    while pos < len(data):
        size = struct.unpack('>I', data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + size]
        if kind == b'IHDR':
            width, height = struct.unpack('>II', body[:8])
        elif kind == b'IDAT':
            packed += body
        pos += size + 12
    raw = zlib.decompress(packed)
    stride = width * 3
    rows, previous = [], bytearray(stride)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            left = row[x - 3] if x >= 3 else 0
            up = previous[x]
            corner = previous[x - 3] if x >= 3 else 0
            if kind == 1:
                add = left
            elif kind == 2:
                add = up
            elif kind == 3:
                add = (left + up) // 2
            elif kind == 4:
                guess = left + up - corner
                pa, pb, pc = abs(guess - left), abs(guess - up), abs(guess - corner)
                add = left if pa <= pb and pa <= pc else up if pb <= pc else corner
            else:
                add = 0
            row[x] = (row[x] + add) & 255
        rows.append(bytes(row))
        previous = row
    return rows


def lit(path, top, bottom):
    """Pixels that are not black in the rows @top to @bottom."""
    if not path.exists():
        return 0
    return sum(1 for row in chunks(path)[top:bottom] for x in range(0, len(row), 3) if row[x:x + 3] != b'\0\0\0')


def finished(name, lines):
    check('Opening: over, to the throne room' in lines, '%s: the opening ends in the throne room' % name,
          (lines or ['no log'])[-1])


# ---- the parts ------------------------------------------------------------------

def part_music(runner):
    # Stopped at the end of the round: the start over is the line itself.
    run = runner.until('music', r'^Opening: round 1 over', timeout=150, speed=12)
    lines = log(run)
    shown = scenes(lines)
    check([s[0] for s in shown] == list(range(48)), 'music: 48 scenes in their order', str([s[0] for s in shown]))
    early = [(s, '%x' % cue) for s, ms, song, cue in shown if song and s > 6 and cue < CUES[s]]
    check(not early, 'music: no scene before its cue', str(early))
    # A cut or a dissolve takes a few sixteenths, a fade up to twenty-four; a
    # scene that follows a fade at the same cue comes after it.
    late = [(b[0], '%x' % b[3]) for a, b in zip(shown, shown[1:])
            if b[2] and CUES[b[0]] and b[0] > 7 and b[3] > max(CUES[b[0]], a[3]) + 0x28]
    check(not late, 'music: every scene at its cue', str(late))
    songs = [s[2] for s in shown]
    check(songs[:1] == [6] and songs[1] == 0 and songs[2:6] == [10] * 4 and songs[6] == 0 and
          songs[7:] == [6] * 41, 'music: MORNING, CRYOMUS from CRYO, MORNING again after the narration', str(songs))
    check([l.split()[1] for l in lines if l.startswith('Music: ') and ' started' in l][:3] ==
          ['MORNING.HSQ', 'CRYOMUS.HSQ', 'MORNING.HSQ'], 'music: the songs started')
    check(any(l.startswith('Voice: PA\\PA190I.VOC') for l in lines) and
          any(l.startswith('Voice: PJ\\PJ190I.VOC') for l in lines), 'music: the faces speak')


def part_silent(runner):
    run = runner.until('silent', r'^Opening: round 1 over', timeout=150, extra=['dune_no_music=1'], speed=16)
    lines = log(run)
    shown = scenes(lines)
    check([s[0] for s in shown] == list(range(48)), 'silent: 48 scenes in their order', str([s[0] for s in shown]))
    check(all(s[2] == 0 for s in shown), 'silent: no song')
    short = [(a[0], b[1] - a[1], TICKS[a[0]] * 5) for a, b in zip(shown, shown[1:]) if b[1] - a[1] < TICKS[a[0]] * 5]
    check(not short, 'silent: each scene stands its ticks', str(short))
    # MTG1 (0x1900 ticks) is the longest stand but one; nothing waits for ever.
    # A face's voice is heard out instead (ddf0), at its own speed.
    voices, scene = {}, None
    for line in lines:
        m = re.match(r'Opening: scene (\d+) at', line)
        scene = int(m.group(1)) if m else scene
        m = re.match(r'Voice: .*, (\d+) ms', line)
        if m:
            voices[scene] = int(m.group(1)) * 16
    slow = [(a[0], b[1] - a[1]) for a, b in zip(shown, shown[1:])
            if a[0] >= 11 and b[1] - a[1] > max(TICKS[a[0]] * 5, voices.get(a[0], 0)) + 14000]
    check(not slow, 'silent: no scene waits for the music', str(slow))


TAP = '''wait 1500
key 304                 # Shift alone does nothing
wait 500
key SPACE               # to the credits
wait 2500
click left 100 100      # to the cards
wait 34000              # the eight cards, the arrival
checkpoint throne
quit
'''


def part_tap(runner):
    shots = ','.join('%d+1500' % (100 + n) for n in range(1, 9))
    run, seconds = runner.run('tap', TAP, extra=['dune_cd_opening_shots=' + shots])
    lines = log(run)
    tap = index(lines, r'^Script line 4: key SPACE')
    check(index(lines, r'^Opening: a key or a click') > tap > index(lines, r'^Script line 2: key 304'),
          'tap: a key ends the opening, Shift alone does not')
    check(any(l.startswith('Opening: credits over (tap)') for l in lines), 'tap: a click ends the credits')
    cards = [int(m.group(2)) for m in (re.match(r'Opening: card (\d) at (\d+) ms', l) for l in lines) if m]
    check(len(cards) == 8, 'tap: eight cards', str(cards))
    check(all(20000 <= b - a < 23000 for a, b in zip(cards, cards[1:])), 'tap: each card stands 20 s',
          str([b - a for a, b in zip(cards, cards[1:])]))
    voiced = []
    for n in range(1, 9):
        card = index(lines, r'^Opening: card %d at' % n)
        voiced.append(card >= 0 and index(lines, r'^Voice: PZ\\PZ00%dI\.VOC, \d+ ms' % n, card) == card + 1)
    check(all(voiced), 'tap: the narrator reads every card', str(voiced))
    texts = [lit(path, 152, 200) for path in sorted((run / 'frames').glob('open-1*.png'))]
    check(len(texts) == 8 and min(texts) > 100, 'tap: every card has its text', str(texts))
    check(index(lines, r'^Opening: arrival') > index(lines, r'^Opening: card 8 over'), 'tap: then the arrival')
    finished('tap', lines)
    plain, _ = runner.run('tap-newgame', 'wait 2500\ncheckpoint throne\nquit\n', opening=False)
    one, two = run / 'frames' / 'throne.png', plain / 'frames' / 'throne.png'
    check(one.exists() and two.exists() and chunks(one) == chunks(two),
          'tap: the throne room is the one a new game shows')


TAPS = '''wait 800
click left 100 100
wait 800
click left 100 100      # the credits end
wait 2500
click left 100 100      # card 1
wait 1500
key SPACE               # card 2
wait 1500
key ESC                 # from a card: to the throne room
wait 3000
quit
'''


def part_taps(runner):
    run, _ = runner.run('taps', TAPS)
    lines = log(run)
    over = [l for l in lines if re.match(r'Opening: card \d over', l)]
    check(over == ['Opening: card 1 over (tap)', 'Opening: card 2 over (tap)'], 'taps: a click ends a card', str(over))
    check(index(lines, r'^Opening: card 4') < 0 and index(lines, r'^Opening: arrival') < 0,
          'taps: Escape on a card leaves the cards and the arrival')
    finished('taps', lines)


FRENCH = '''wait 800
click left 100 100
wait 800
click left 100 100
wait 5000
quit
'''


def part_french(runner):
    pictures = []
    for name, extra in (('french-en', ['dune_language=1']), ('french-fr', ['dune_language=2'])):
        run, _ = runner.run(name, FRENCH, extra=extra + ['dune_cd_opening_shots=101+1500'])
        found = list((run / 'frames').glob('open-101-*.png'))
        pictures.append(chunks(found[0])[152:] if found else None)
    check(None not in pictures and pictures[0] != pictures[1], "french: the card's words change with the language")


def part_esc(runner):
    run, _ = runner.run('esc', 'wait 1500\nkey ESC\nwait 5000\ncheckpoint throne\nquit\n')
    lines = log(run)
    check(any(l.startswith('Opening: Esc, to the throne room') for l in lines) and
          index(lines, r'^Opening: credits') < 0 and index(lines, r'^Opening: card') < 0 and
          index(lines, r'^Opening: arrival') < 0, 'esc: Escape goes to the throne room at once')
    finished('esc', lines)
    run, _ = runner.run('esc-credits', 'wait 800\nkey SPACE\nwait 1000\nkey ESC\nwait 4000\nquit\n')
    lines = log(run)
    check(any(l.startswith('Opening: credits over (Esc)') for l in lines) and index(lines, r'^Opening: card') < 0,
          'esc: Escape in the credits leaves them and the cards')
    finished('esc-credits', lines)


def part_touch(runner):
    # On a touch screen the right button is a click: Android sends it for a finger
    # held over half a second, and for two fingers, which cannot be told apart.
    run, _ = runner.run('touch', 'wait 1500\nclick right 100 100\nwait 5000\nquit\n', extra=['dune_test_touchscreen=1'])
    lines = log(run)
    check(index(lines, r'^Opening: a key or a click, to the credits') >= 0 and index(lines, r'^Opening: Esc') < 0,
          'touch: a right button is a click on a touch screen, not Escape')
    run, _ = runner.run('touch-esc', 'wait 1500\nkey ESC\nwait 5000\nquit\n', extra=['dune_test_touchscreen=1'])
    lines = log(run)
    check(any(l.startswith('Opening: Esc, to the throne room') for l in lines),
          'touch: Escape from the keyboard still goes to the throne room')
    finished('touch-esc', lines)
    run, _ = runner.run('touch-mouse', 'wait 1500\nclick right 100 100\nwait 1500\nquit\n')
    lines = log(run)
    check(any(l.startswith('Opening: a key or a click') for l in lines) and index(lines, r'^Opening: credits') >= 0,
          'touch: without a touch screen the right button is a click')


def part_stall(runner):
    # The credits' song (3): a music driver that stops for 10 s of the opening's
    # clock is given up for that scene only, and the cards start the song again.
    run, _ = runner.run('stall', 'wait 1500\nkey SPACE\nwait 25000\nkey ESC\nwait 3000\nquit\n',
                        extra=['dune_cd_opening_stall=200'], timeout=120)
    lines = log(run)
    stop = index(lines, r'^Opening: test, the music driver stops')
    rule = index(lines, r'^Opening: the music driver does not run', stop) if stop >= 0 else -1
    again = index(lines, r'^Music: \S+ started', rule) if rule >= 0 else -1
    card = index(lines, r'^Opening: card 1 at')
    check(stop >= 0 and rule > stop and 0 <= again < card, 'stall: the cards start their song after a stall',
          'stop %d, rule %d, song %d, card %d' % (stop, rule, again, card))
    finished('stall', lines)


def part_quit(runner):
    run, seconds = runner.run('quit', 'wait 3000\nquit\n', speed=1)
    check('Opening: quit' in log(run), 'quit: in a scene')
    check(seconds < 12, 'quit: at once in a scene', '%.1f s' % seconds)
    run, seconds = runner.run('quit-credits', 'wait 800\nkey SPACE\nwait 2500\nquit\n', speed=1)
    lines = log(run)
    check('Opening: quit' in lines and index(lines, r'^Opening: card') < 0, 'quit: in the credits')
    check(seconds < 12, 'quit: at once in the credits', '%.1f s' % seconds)


def damaged_copy(data, folder):
    """A copy of the CD's files with some spoiled: unreadable ones, and ones cut short.
    The archive's directory stays as it is, the game is known by its first bytes."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    os.symlink(data / 'DNCDPRG.EXE', folder / 'DNCDPRG.EXE')
    archive = folder / 'DUNE.DAT'
    # A clone where the file system has them: no second copy on the disk.
    if subprocess.run(['cp', '-c', str(data / 'DUNE.DAT'), str(archive)], stderr=subprocess.DEVNULL).returncode:
        shutil.copyfile(data / 'DUNE.DAT', archive)
    os.chmod(archive, 0o644)
    broken = ['VIRGIN.HNM', 'MTG1.HNM', 'BACK.HSQ', 'ATTACK.HSQ', 'INT05.HSQ', 'PA\\PA190I.VOC', 'PZ\\PZ001I.VOC',
              'CREDITS.HNM', 'XPLAIN9.HSQ']
    short = ['PLANT.HNM', 'MTG2.HNM', 'INT07.HSQ', 'SUNRS.HSQ', 'MORNING.HSQ']
    with open(archive, 'r+b') as stream:
        entries = struct.unpack('<H', stream.read(2))[0]
        records = [stream.read(25) for i in range(entries)]
        found = set()
        for record in records:
            name = record[:16].split(b'\0')[0].decode('latin1').upper()
            size, offset = struct.unpack_from('<II', record, 16)
            if name not in broken and name not in short:
                continue
            found.add(name)
            stream.seek(offset)
            head = bytearray(stream.read(6))
            stream.seek(offset)
            if name in short:
                stream.seek(offset + size // 3)
                stream.write(bytes(size - size // 3))
            elif name.endswith('.HSQ'):
                head[2] = 1
                head[5] = (head[5] - 1) & 255  # the header's sum stays 0xAB: packed, and refused
                stream.write(head)
            else:
                stream.write(bytes(64))
    check(len(found) == len(broken) + len(short), 'files: the archive holds what is spoiled',
          str(sorted((set(broken) | set(short)) - found)))


def part_files(runner):
    folder = runner.out / 'files-data'
    damaged_copy(Path(runner.data), folder)
    try:
        run = runner.until('files', r'^Opening: round 1 over', timeout=150, data=folder, speed=16)
        lines = log(run)
        shown = scenes(lines)
        skipped = [int(m.group(1)) for m in (re.match(r'Opening: scene (\d+) skipped', l) for l in lines) if m]
        check([s[0] for s in shown] == list(range(48)), 'files: the round goes through', str([s[0] for s in shown]))
        check(all(n in skipped for n in (0, 12, 17, 25, 26, 28, 30)),
              'files: the scenes of the spoiled files are passed over', str(skipped))
        run, _ = runner.run('files-cards', 'wait 800\nkey SPACE\nwait 2500\nclick left 9 9\nwait 4000\nkey SPACE\n'
                            'wait 5000\nquit\n', data=folder)
        lines = log(run)
        check(index(lines, r'^Opening: card 2 at') >= 0 and
              index(lines, r'^Voice: no recording PZ\\PZ001I\.VOC') >= 0,
              'files: without the credits or a voice the cards go on')
        taps = 'wait 800\nkey SPACE\nwait 1000\nkey SPACE\n' + 'wait 900\nkey SPACE\n' * 8
        run, _ = runner.run('files-arrival', taps + 'wait 4000\nquit\n', data=folder)
        finished('files-arrival', log(run))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# The long ones first: two run at a time.
PARTS = ['files', 'tap', 'music', 'silent', 'taps', 'french', 'esc', 'touch', 'stall', 'quit']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('engine')
    parser.add_argument('output')
    parser.add_argument('--data', default=os.path.expanduser('~/Cryogenic-local/data'))
    parser.add_argument('--only', nargs='+', choices=PARTS)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    runner = Runner(Path(args.engine).resolve(), out, Path(args.data).resolve())
    began = time.time()

    def part(name):
        started = time.time()
        try:
            globals()['part_' + name](runner)
        except Exception as error:  # one part's fault must not hide the others
            check(False, '%s: the part runs' % name, repr(error))
        print('     cd opening: %s took %d s' % (name, time.time() - started), flush=True)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(part, args.only or PARTS))
    print('%d failed, %d s' % (len(FAILED), time.time() - began))
    return 1 if FAILED else 0


if __name__ == '__main__':
    sys.exit(main())
