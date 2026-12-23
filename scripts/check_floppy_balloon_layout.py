#!/usr/bin/env python3
"""Compare the engine's DOS line layout with the original's own routine.

CS:99d3 lays out the text of every DOS floppy balloon and of the troop's popup
on the map (the DOS CD's 8e16 is the same code). It is run here by itself in a
CPU emulator, with the justify test that follows it (CS:99ad), on the pages of
the floppy's six phrase files. The engine's layoutSubtitleLines is cut out of
scene.cpp, compiled and run on the same pages. The words of each line and the
gaps drawn between them must be the same at each width the DOS game uses.

The pages are the plain phrases (every byte below 0x80, a page break splitting
a phrase into pages). A phrase whose only codes are a nested sentence, a name
or a number is taken with a made-up word or number in each code's place, the
same bytes for both sides; this covers the troop's report (PHRASE12, 22 and 32,
phrases 259 to 265). Phrases with other codes are left out, and so are the
pages with a 0x06, after which the original measures with its small font: the
engine has no such switch.

This is the original's code run on a made-up data segment, not the game:
nothing is drawn. The code segment and the emulator are supplied by the user
and are not part of the repository.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import dune_sprite_sheet

CODE_SHA256 = 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
CODE_SEGMENT = 0x1000
DATA_SEGMENT = 0x3000
STACK_SEGMENT = 0x5000
LAYOUT, JUSTIFY_TEST = 0x99d3, 0x99ad
TEXT = 0x1000
RETURN = 0xfffe
# The text widths the DOS floppy lays out in: the three balloons less their 40
# and 16 margins, and the troop's popup less 5 (CS:876d). The CD's 288-pixel
# strip is not run: its routine divides by a word, the floppy's by a byte.
BUDGETS = (136, 144, 152, 148)
PHRASES = ('PHRASE11', 'PHRASE12', 'PHRASE21', 'PHRASE22', 'PHRASE31', 'PHRASE32')
PAGE_BREAK = 0xfe
TOO_LONG = 200  # CS:9a54: a word wider than the line; the page cannot be laid out

DRIVER = r'''
#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>
typedef unsigned int uint;
typedef unsigned char byte;
namespace Common {
struct String : std::string {
	String() {}
	String &operator+=(char c) { push_back(c); return *this; }
};
template<class T> struct Array : std::vector<T> {};
}
#define MAX std::max
static byte widths[128];
struct Panel {
	int textWidth(const char *text, bool) const {
		int width = 0;
		for (; *text; ++text)
			width += widths[(byte)*text & 0x7f];
		return width;
	}
};
%s
int main() {
	if (fread(widths, 1, 128, stdin) != 128)
		return 1;
	Panel panel;
	int budget, length;
	while (scanf("%%d %%d", &budget, &length) == 2) {
		Common::String text;
		for (int i = 0; i < length; ++i) {
			uint c;
			if (scanf("%%2x", &c) != 1)
				return 1;
			text += (char)c;
		}
		Common::Array<SubtitleLine> lines;
		layoutSubtitleLines(panel, text, budget, true, lines);
		printf("%%u", (uint)lines.size());
		for (uint i = 0; i < lines.size(); ++i)
			printf(" %%u %%d %%d", (uint)lines[i].words.size(), lines[i].advance, lines[i].pad);
		printf("\n");
	}
	return 0;
}
'''


def engine_layout(source):
    text = source.read_text()
    start = text.index('struct SubtitleLine {')
    end = text.index('} // namespace', start)
    return text[start:end]


def page_bytes(data):
    """Yield (file, phrase, page, bytes as the original's expanded buffer holds them)."""
    for name in PHRASES:
        bank = dune_sprite_sheet.unhsq((data / (name + '.HSQ')).read_bytes())
        for phrase in range(struct.unpack_from('<H', bank, 0)[0] // 2):
            start = struct.unpack_from('<H', bank, 2 * phrase)[0]
            raw = bank[start:bank.index(b'\xff', start)]
            out, i, known = bytearray(), 0, True
            while i < len(raw):
                c = raw[i]
                i += 1
                if c < 0x80 or c == PAGE_BREAK:
                    out.append(c)
                elif c == 0x80:      # another sentence
                    out += b'Arrakeen'
                    i += 2
                elif c < 0x90:       # a sentence named by the game's table
                    out += (b'On trial', b'Expert', b'very talented', b'Beginner')[c & 3]
                elif c < 0xa0:       # a number
                    out += b'%d' % (7 + 11 * (c & 0xf) + raw[i] % 40)
                    i += 1
                else:
                    known = False
                    break
            if known:
                for page, text in enumerate(bytes(out).split(bytes([PAGE_BREAK]))):
                    if text:
                        yield name, phrase, page, text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--floppy-code', type=Path, required=True, help='the 64 KiB code segment of the original')
    parser.add_argument('--game-data', type=Path, required=True, help='the floppy release')
    parser.add_argument('--source', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'third_party/scummvm/engines/dune/scene.cpp',
                        help='the scene.cpp whose layoutSubtitleLines is compared')
    parser.add_argument('--cxx', default='c++')
    parser.add_argument('--unicorn-dir', type=Path)
    args = parser.parse_args()
    if args.unicorn_dir:
        sys.path.insert(0, str(args.unicorn_dir))
    import unicorn
    from unicorn import x86_const as x

    code = args.floppy_code.read_bytes()
    if len(code) != 65536 or hashlib.sha256(code).hexdigest() != CODE_SHA256:
        raise SystemExit('unexpected floppy code segment')
    # The 256 width bytes of DUNECHAR are the data segment's tables at 0xf332 and 0xf3b2.
    widths = dune_sprite_sheet.unhsq((args.game_data / 'DUNECHAR.HSQ').read_bytes())[:256]

    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0, 0x100000)
    cpu.mem_write(CODE_SEGMENT << 4, code)
    data_base = DATA_SEGMENT << 4
    cpu.mem_write(data_base + 0xf332, widths[:128])
    cpu.mem_write(data_base + 0xf3b2, widths[128:])

    def word(offset, value=None):
        if value is None:
            return struct.unpack('<H', cpu.mem_read(data_base + offset, 2))[0]
        cpu.mem_write(data_base + offset, struct.pack('<H', value))

    def call(address):
        for register, value in ((x.UC_X86_REG_CS, CODE_SEGMENT), (x.UC_X86_REG_DS, DATA_SEGMENT),
                                (x.UC_X86_REG_SS, STACK_SEGMENT), (x.UC_X86_REG_SP, 0xff00),
                                (x.UC_X86_REG_SI, TEXT)):
            cpu.reg_write(register, value)
        cpu.mem_write((STACK_SEGMENT << 4) + 0xff00, struct.pack('<H', RETURN))
        cpu.emu_start((CODE_SEGMENT << 4) + address, (CODE_SEGMENT << 4) + RETURN, count=200000)
        if cpu.reg_read(x.UC_X86_REG_IP) != RETURN:
            raise SystemExit(f'{address:04x} did not return')

    def original(text, budget):
        cpu.mem_write(data_base + TEXT, text + b'\xff')
        word(0x42e6, budget)
        word(0x42f7, 0xf332)
        word(0x2a34, 0)
        cpu.mem_write(data_base + 0x42f0, b'\x09')
        call(LAYOUT)
        count = word(0xa517)
        if count == TOO_LONG:
            return None
        call(JUSTIFY_TEST)
        justify = cpu.mem_read(data_base + 0x42f0, 1)[0] & 1
        lines = []
        for i in range(count):
            words, advance, remainder = (word(0xa519 + 6 * i + 2 * k) for k in range(3))
            # CS:97bf-97d0: one word, or no justification, draws 6-pixel gaps.
            lines.append((words, advance, remainder) if words > 1 and justify else (words, 6, 0))
        return lines

    cases, small = [], 0
    for name, phrase, page, text in page_bytes(args.game_data):
        if 6 in text:
            small += 1
            continue
        for budget in BUDGETS:
            lines = original(text, budget)
            if lines is not None:
                cases.append((name, phrase, page, budget, text, lines))

    with tempfile.TemporaryDirectory() as temporary:
        driver, binary = Path(temporary) / 'layout.cpp', Path(temporary) / 'layout'
        driver.write_text(DRIVER % engine_layout(args.source))
        subprocess.run([args.cxx, '-std=c++11', '-O1', '-o', str(binary), str(driver)], check=True)
        feed = bytearray(widths[:128])
        for *_, budget, text, _lines in cases:
            # SentenceBank keeps a carriage return and the glyphs: CS:9a99
            # counts and 97e0 draws every byte from 0x15 (the German letters).
            kept = bytes(c for c in text if c == 0x0d or c >= 0x15)
            feed += b'%d %d\n%s\n' % (budget, len(kept), kept.hex().encode())
        output = subprocess.run([str(binary)], input=bytes(feed), capture_output=True, check=True).stdout

    different = []
    for (name, phrase, page, budget, text, lines), answer in zip(cases, output.decode().split('\n')):
        values = [int(v) for v in answer.split()]
        ours = [tuple(values[1 + 3 * i:4 + 3 * i]) for i in range(values[0])]
        ours = [line if line[0] > 1 else (line[0], 6, 0) for line in ours]
        if ours != lines:
            different.append((name, phrase, page, budget, lines, ours))
    for name, phrase, page, budget, lines, ours in different[:12]:
        print(f'differs: {name} phrase {phrase} page {page} width {budget}: original {lines} engine {ours}')
    empty = sum(1 for case in cases if any(line[0] == 0 for line in case[5]))
    reports = sum(1 for case in cases if case[0][-1] == '2' and 259 <= case[1] <= 265)
    total = f'{len(cases)} page and width states ({empty} with an empty line, {reports} of the troop report)'
    print(f'{small} pages with the small font are left out')
    if different:
        print(f'FAIL layout: {len(different)} of {total} differ from the original\'s 99d3')
        return 1
    print(f'PASS layout: the engine lays out all {total} as the original\'s 99d3 does')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
