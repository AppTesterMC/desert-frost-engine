#!/usr/bin/env python3
"""Compare the engine's battle gauge with the original's own routine.

Floppy CS:6e98 (callback 6ef5) and CD seg000:60f8 compute the gauge of a
battle at a place from its chain of troops: the chiefs' lines read it (ds:fd,
6144) and the place panel draws it. They are run here by themselves in a CPU
emulator, on many made-up data segments holding one place and its chain of
troops; the engine's World::battleGauge is cut out of battle.cpp, compiled
against a small stand-in for the data and run on the same segments. Every
result must be the same. Many of the cases are nearly even battles, where the
original's rounding of a negative difference (it adds 255 to the dividend)
shows. Built as a release that is not DOS (the Amiga, the Sega CD), whose
routines were not read, the function must give the plain division it gave
before. The check also reads map.cpp and world.h: the place panel must use the
same function and there must be no second gauge.

This is the original's code run on a made-up data segment, not the game. The
code and the emulator are supplied by the user and are not part of the
repository.
"""
import argparse
import hashlib
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile

CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
CODE_SEGMENT, DATA_SEGMENT, STACK_SEGMENT, RETURN = 0x1000, 0x3000, 0x5000, 0xfffe
ROUTINES = {'floppy': 0x6e98, 'cd': 0x60f8}
DATA_BYTES = 0x1400
PLACE, PLACE_INDEX = 0x100 + 3 * 28, 3
TROOPS, TROOP_SIZE, TROOP_COUNT = 0x8aa, 27, 68
NEXT, OCCUPATION, KILLED, LOST, BITS, POPULATION = 1, 3, 0x0c, 0x0e, 0x10, 0x1a

DRIVER = r'''
#include <cstdio>
#include <vector>
#include <algorithm>
typedef unsigned int uint;
typedef unsigned char byte;
typedef unsigned short uint16;
typedef unsigned int uint32;
#define MAX std::max
#define READ_LE_UINT16(p) ((uint16)((p)[0] | ((p)[1] << 8)))
namespace Common {
template<class T> struct Array : std::vector<T> {};
}
enum { kOcc = 3, kDepC = 0x0c, kDepE = 0x0e, kPopulation = 0x1a };
static bool harkonnen(const byte *t) { return (t[0x10] & 0x80) != 0; }
struct World {
	enum { kTroopTable = 0x8aa, kTroopSize = 27, kTroops = 68 };
	bool dos() const { return %s; }
	struct { byte vars[%d]; } _state;
	byte *troopRecord(uint id) { return _state.vars + kTroopTable + (id - 1) * kTroopSize; }
	void troopsAt(uint index, Common::Array<uint> &ids) const {
		ids.clear();
		uint id = _state.vars[0x100 + index * 28 + 9];
		while (id >= 1 && id <= kTroops && ids.size() < kTroops) {
			ids.push_back(id);
			id = _state.vars[kTroopTable + (id - 1) * kTroopSize + 1];
		}
	}
	byte battleGauge(uint index)%s;
};
%s
int main() {
	static World world;
	while (fread(world._state.vars, 1, %d, stdin) == %d)
		printf("%%u\n", world.battleGauge(%d));
	return 0;
}
'''


def engine_function(text):
    """World::battleGauge's definition as battle.cpp holds it, and whether it is const."""
    match = re.search(r'^byte World::battleGauge\(uint index\)( const)? \{\n.*?^\}\n', text, re.S | re.M)
    if not match:
        raise SystemExit('battle.cpp has no World::battleGauge(uint index)')
    return match.group(0), bool(match.group(1))


def cases(count):
    """Data segments with one place and a chain of troops; sums stay below 65536."""
    rng = random.Random(1)
    out = []
    for number in range(count):
        ds = bytearray(DATA_BYTES)
        near = number % 2
        size = rng.randint(1, 8)
        chain = rng.sample(range(1, TROOP_COUNT + 1), size)
        ds[PLACE + 9] = chain[0]
        base = rng.randint(1, 250)
        for i, troop in enumerate(chain):
            at = TROOPS + (troop - 1) * TROOP_SIZE
            ds[at + NEXT] = chain[i + 1] if i + 1 < size else 0
            enemy = i % 2 == 0 if near else rng.random() < 0.4
            ds[at + BITS] = 0x80 if enemy else 0
            ds[at + OCCUPATION] = 6 if near and not enemy else rng.choice((0x0c, 0x0e, 0x2c) if enemy else (6, 6, 6, 0, 4, 0x26, 0x86, 0xa0))
            ds[at + POPULATION] = max(0, min(255, base + rng.randint(-3, 3))) if near else rng.randint(0, 255)
            span = 12 if near else 8000
            struct.pack_into('<HH', ds, at + KILLED, rng.randint(0, span), rng.randint(0, span))
        out.append(bytes(ds))
    return out


def plain(ds):
    """The gauge without the DOS rounding: the other releases' rule."""
    ids, troop = [], ds[PLACE + 9]
    while 1 <= troop <= TROOP_COUNT and len(ids) < TROOP_COUNT:
        ids.append(troop)
        troop = ds[TROOPS + (troop - 1) * TROOP_SIZE + NEXT]
    h = f = killed = lost = 0
    for troop in ids:
        at = TROOPS + (troop - 1) * TROOP_SIZE
        if ds[at + BITS] & 0x80:
            h += ds[at + POPULATION]
        elif ds[at + OCCUPATION] == 6:
            f += ds[at + POPULATION]
            killed += struct.unpack_from('<H', ds, at + KILLED)[0]
            lost += struct.unpack_from('<H', ds, at + LOST)[0]
    fremen = (f << 8) // (f + lost) if f + lost else 0
    enemy = (h << 8) // (h + killed) if h + killed else 0
    big, difference = max(fremen, enemy), fremen - enemy
    ratio = abs(difference * 256) // big * (1 if difference >= 0 else -1) if big else 0
    return ((ratio >> 1) + 0x80) & 0xff


def original(code, address, segments):
    import unicorn
    from unicorn import x86_const as x
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0, 0x100000)
    cpu.mem_write(CODE_SEGMENT << 4, code)
    results = []
    for ds in segments:
        cpu.mem_write(DATA_SEGMENT << 4, ds)
        for register, value in ((x.UC_X86_REG_CS, CODE_SEGMENT), (x.UC_X86_REG_DS, DATA_SEGMENT),
                                (x.UC_X86_REG_ES, DATA_SEGMENT), (x.UC_X86_REG_SS, STACK_SEGMENT),
                                (x.UC_X86_REG_SP, 0xff00), (x.UC_X86_REG_DI, PLACE)):
            cpu.reg_write(register, value)
        cpu.mem_write((STACK_SEGMENT << 4) + 0xff00, struct.pack('<H', RETURN))
        cpu.emu_start((CODE_SEGMENT << 4) + address, (CODE_SEGMENT << 4) + RETURN, count=100000)
        if cpu.reg_read(x.UC_X86_REG_IP) != RETURN:
            raise SystemExit(f'{address:04x} did not return')
        results.append(cpu.reg_read(x.UC_X86_REG_AX) & 0xff)
    return results


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--floppy-code', type=Path, required=True, help='the 64 KiB code segment of the floppy program')
    parser.add_argument('--cd-program', type=Path, help='DNCDPRG.EXE: the CD routine too')
    parser.add_argument('--source', type=Path, default=root / 'third_party/scummvm/engines/dune',
                        help='the engine folder (battle.cpp, map.cpp, world.h)')
    parser.add_argument('--unicorn-dir', type=Path, help='folder of the unicorn package, if it is not installed')
    parser.add_argument('--cases', type=int, default=4000, help='how many random cases to compare')
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    code = args.floppy_code.read_bytes()
    if len(code) != 65536 or hashlib.sha256(code).hexdigest() != CODE_SHA256:
        raise SystemExit('unexpected floppy code segment')
    programs = {'floppy': code}
    if args.cd_program:
        programs['cd'] = args.cd_program.read_bytes()[0x200:0x10200]

    segments = cases(args.cases)
    wrong = []
    body, const = engine_function((args.source / 'battle.cpp').read_text())
    if not const:
        wrong.append('World::battleGauge is not const')
    if 'battleGauge(index)' not in (args.source / 'map.cpp').read_text():
        wrong.append("map.cpp's place panel does not use battleGauge")
    if re.search(r'battleBalance\(uint index\)', (args.source / 'world.h').read_text()):
        wrong.append('world.h still declares a second gauge, battleBalance(uint index)')
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        results = {}
        for name, dos in (('dos', 'true'), ('other', 'false')):
            (folder / (name + '.cpp')).write_text(DRIVER % (dos, DATA_BYTES, ' const' if const else '', body,
                                                            DATA_BYTES, DATA_BYTES, PLACE_INDEX))
            subprocess.run(['c++', '-std=c++11', '-o', str(folder / name), str(folder / (name + '.cpp'))], check=True)
            output = subprocess.run([str(folder / name)], input=b''.join(segments), capture_output=True, check=True)
            results[name] = [int(line) for line in output.stdout.split()]
            if len(results[name]) != len(segments):
                raise SystemExit(f'the engine gave {len(results[name])} results for {len(segments)} cases')
    engine = results['dos']
    different = [i for i in range(len(segments)) if results['other'][i] != plain(segments[i])]
    if different:
        i = different[0]
        wrong.append(f'other releases: {len(different)} of {len(segments)} gauges differ from the plain division, '
                     f'the first case {i}: {plain(segments[i]):#x}, engine {results["other"][i]:#x}')
    for release, program in programs.items():
        expected = original(program, ROUTINES[release], segments)
        different = [i for i in range(len(segments)) if engine[i] != expected[i]]
        if different:
            i = different[0]
            wrong.append(f'{release}: {len(different)} of {len(segments)} gauges differ, the first case {i}: '
                         f'original {expected[i]:#x}, engine {engine[i]:#x}')
    if wrong:
        print('FAIL battle gauge: ' + '; '.join(wrong), file=sys.stderr)
        return 1
    print(f'PASS battle gauge: {len(segments)} chains, {", ".join(programs)}: the same as the original; '
          'the other releases keep the plain division')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
