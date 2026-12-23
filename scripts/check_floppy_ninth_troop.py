#!/usr/bin/env python3
"""Check what a ninth friendly troop does on arriving at a full place (DOS floppy).

A copy of the original's save at the start of chapter 7 (ch07/saves/DUNE21S1.SAV,
checked by SHA-256) is rebuilt into a constructed state: at one sietch a held
Harkonnen troop and eight Fremen troops, the third and the sixth of them freed
people who do not work for Paul yet (occupation 0xa0), and a ninth Fremen troop
on the march that reaches the sietch in the next period. The engine loads it,
lets two periods pass and saves. The original's own link and make-room routines
(CS:921b and 92c8, with 9288 and 744b under them) are run in a CPU emulator on
the same data segment, and the troops' chain links, slots and place words, the
place's first troop and the occupation and population of the three troops that
could leave must be the same in the engine's save.

This runs the original's code on a constructed data segment, not the game. The
code segment, the save and the emulator are supplied by the user and are not
part of the repository.
"""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys

import dune_save_patch

CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
SAVE_SHA256 = '5469b02acea5c5adf9dd87e08c9828bec513b44cc5073a2eeb0ed5fe3761fe2a'
DATA_BYTES = 4718
PLACES, PLACE_SIZE = 0x100, 28
TROOPS, TROOP_SIZE, TROOP_COUNT = 0x8aa, 27, 68
NEXT, SLOT, OCCUPATION, PLACE, LONGITUDE, BITS, POPULATION = 1, 2, 3, 4, 6, 0x10, 0x1a
SIETCH = 10                    # a sietch away from Paul, its troop 8 alone there
HELD = 27                      # a Harkonnen troop, made a held one
EIGHT = (8, 1, 2, 4, 5, 6, 7, 9)
FREED = (2, 6)                 # the third and the sixth of the eight
NINTH = 10
CODE_SEGMENT, DATA_SEGMENT, STUB_SEGMENT, RETURN = 0x1000, 0x3000, 0x8000, 0xfffe


def troop(number):
    return TROOPS + (number - 1) * TROOP_SIZE


def build(ds):
    """Rebuild the chains of the save's data segment in place."""
    place_word = PLACES + SIETCH * PLACE_SIZE
    moved = (HELD,) + EIGHT + (NINTH,)
    for index in range(70):
        head = PLACES + index * PLACE_SIZE + 9
        number, previous = ds[head], None
        while 1 <= number <= TROOP_COUNT:
            following = ds[troop(number) + NEXT]
            if number in moved:
                if previous is None:
                    ds[head] = following
                else:
                    ds[troop(previous) + NEXT] = following
                ds[troop(number) + NEXT] = 0
            else:
                previous = number
            number = following
    if ds[place_word + 9]:
        raise SystemExit('the sietch is not empty')
    chain = (HELD,) + EIGHT
    ds[place_word + 9] = chain[0]
    for position, number in enumerate(chain):
        record = troop(number)
        ds[record + NEXT] = chain[position + 1] if position + 1 < len(chain) else 0
        ds[record + SLOT] = 9 if number == HELD else EIGHT.index(number) + 1
        ds[record + OCCUPATION] = 0xac if number == HELD else 0xa0 if number in FREED else 0x00
        struct.pack_into('<H', ds, record + PLACE, place_word)
        ds[record + LONGITUDE:record + LONGITUDE + 4] = ds[place_word + 2:place_word + 6]
    record = troop(NINTH)
    ds[record + OCCUPATION] = 0x40        # hired, on the march
    ds[record + SLOT] = 0
    struct.pack_into('<H', ds, record + PLACE, place_word)
    ds[record + LONGITUDE:record + LONGITUDE + 4] = ds[place_word + 2:place_word + 6]


def original(code, ds):
    """CS:921b, the moving bit cleared (90bb), then CS:92c8, on a copy of ds."""
    import unicorn
    from unicorn import x86_const as x
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0, 0x100000)
    cpu.mem_write(CODE_SEGMENT << 4, code)
    # The mouse cursor and the map's troop icons are not part of the question.
    for callee in (0xdd7c, 0xdd8f, 0xc46e):
        cpu.mem_write((CODE_SEGMENT << 4) + callee, b'\xc3')
    base = DATA_SEGMENT << 4
    cpu.mem_write(base, bytes(ds))

    def call(address):
        for register, value in ((x.UC_X86_REG_CS, CODE_SEGMENT), (x.UC_X86_REG_DS, DATA_SEGMENT),
                                (x.UC_X86_REG_ES, DATA_SEGMENT), (x.UC_X86_REG_SS, DATA_SEGMENT),
                                (x.UC_X86_REG_SP, 0xfff0), (x.UC_X86_REG_SI, troop(NINTH)),
                                (x.UC_X86_REG_DI, PLACES + SIETCH * PLACE_SIZE)):
            cpu.reg_write(register, value)
        cpu.mem_write(base + 0xfff0, struct.pack('<H', RETURN))
        cpu.emu_start((CODE_SEGMENT << 4) + address, (CODE_SEGMENT << 4) + RETURN, count=100000)
        if cpu.reg_read(x.UC_X86_REG_IP) != RETURN:
            raise SystemExit(f'{address:04x} did not return')

    call(0x921b)
    record = base + troop(NINTH) + OCCUPATION
    cpu.mem_write(record, bytes([cpu.mem_read(record, 1)[0] & 0xbf]))
    call(0x92c8)
    return cpu.mem_read(base, len(ds))


def facts(ds):
    """What both sides must agree on."""
    found = {'first troop of the sietch': ds[PLACES + SIETCH * PLACE_SIZE + 9]}
    for number in (HELD,) + EIGHT + (NINTH,):
        record = troop(number)
        found[f'troop {number}'] = (ds[record + NEXT], ds[record + SLOT],
                                    struct.unpack_from('<H', ds, record + PLACE)[0])
    for number in (HELD,) + FREED:
        record = troop(number)
        found[f'troop {number} occupation and population'] = (ds[record + OCCUPATION], ds[record + POPULATION])
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, required=True, help="the chapters run's ch07/saves folder")
    parser.add_argument('--floppy-code', type=Path, required=True, help='the 64 KiB code segment of the original')
    parser.add_argument('--unicorn-dir', type=Path)
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    code = args.floppy_code.read_bytes()
    if len(code) != 65536 or hashlib.sha256(code).hexdigest() != CODE_SHA256:
        raise SystemExit('unexpected floppy code segment')
    seed = args.saves.resolve(strict=True) / 'DUNE21S1.SAV'
    packed = seed.read_bytes()
    if hashlib.sha256(packed).hexdigest() != SAVE_SHA256:
        raise SystemExit('DUNE21S1.SAV is not the save this check builds on')

    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    body = dune_save_patch.unpack(packed)
    base = len(body) - DATA_BYTES
    state = bytearray(body[base:])
    build(state)
    body[base:] = state
    (out / 'saves' / 'DUNE21S1.SAV').write_bytes(dune_save_patch.pack(body, packed))
    expected = facts(original(code, state))

    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(root / 'tests/regression/floppy-ninth-troop.script') + '\n')
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), 'dune:dune'],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode == 0 or log_path.is_file():
            break
    for audio in out.rglob('audio.raw'):
        audio.unlink()
    saved = out / 'saves' / 'DUNE21S2.SAV'
    if result.returncode or not saved.is_file():
        print(f'FAIL ninth-troop: engine exit {result.returncode}; no save; artifacts: {out}', file=sys.stderr)
        return 1
    body = dune_save_patch.unpack(saved.read_bytes())
    ours = facts(body[len(body) - DATA_BYTES:])
    wrong = [f'{key}: original {value}, engine {ours[key]}' for key, value in expected.items() if ours[key] != value]
    if wrong:
        print('FAIL ninth-troop: ' + '; '.join(wrong) + f'; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS ninth-troop: the first freed troop leaves and the arriving troop takes its slot, '
          f'as in the original ({len(expected)} facts); artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
