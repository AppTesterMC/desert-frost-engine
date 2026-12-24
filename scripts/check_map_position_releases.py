#!/usr/bin/env python3
"""Check which releases move Paul's map mark away from the place he left.

The DOS programs put Paul's sign, the density window's mark and the far
sietches round his own position, in flight and in the open desert too (floppy
CS:42d8, CD 407e). The Amiga's and the Sega CD's routines were not read, so
they keep the engine's earlier rule: the place he was last at. The check cuts
MapScreen::paulPosition out of map.cpp, compiles it against a small stand-in
for the data and runs it at a place, in the desert and in flight, built as a
DOS release and as another one. No game data is needed.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

DRIVER = r'''
#include <cstdio>
typedef unsigned short uint16;
typedef short int16;
struct Location { uint16 longitude; signed char latitude; };
struct World {
	bool dos() const { return %s; }
	unsigned currentLocation() const { return 0; }
	Location location(unsigned) const { Location l = { 100, 10 }; return l; }
};
struct MapScreen {
	World _world;
	bool _flying = false, _paulInDesert = false;
	uint16 _flightLongitude = 300, _paulLongitude = 200;
	int16 _flightLatitude = 30, _paulLatitude = 20;
	void paulPosition(uint16 &longitude, int16 &latitude) const;
};
%s
int main() {
	for (int state = 0; state < 3; ++state) {
		MapScreen map;
		map._paulInDesert = state == 1;
		map._flying = state == 2;
		uint16 longitude;
		int16 latitude;
		map.paulPosition(longitude, latitude);
		printf("%%u/%%d ", longitude, latitude);
	}
	return 0;
}
'''

EXPECTED = {'DOS': ('true', ['100/10', '200/20', '300/30']),
            'other': ('false', ['100/10', '100/10', '100/10'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'third_party/scummvm/engines/dune',
                        help='the engine folder (map.cpp)')
    args = parser.parse_args()
    match = re.search(r'^void MapScreen::paulPosition\(.*?^\}\n', (args.source / 'map.cpp').read_text(), re.S | re.M)
    if not match:
        raise SystemExit('map.cpp has no MapScreen::paulPosition')
    wrong = []
    with tempfile.TemporaryDirectory() as folder:
        for name, (dos, expected) in EXPECTED.items():
            source = Path(folder) / (name + '.cpp')
            source.write_text(DRIVER % (dos, match.group(0)))
            subprocess.run(['c++', '-std=c++11', '-o', str(source.with_suffix('')), str(source)], check=True)
            got = subprocess.check_output([str(source.with_suffix(''))], text=True).split()
            if got != expected:
                wrong.append('%s: at a place, in the desert and in flight %s, expected %s' % (name, got, expected))
    if wrong:
        print('FAIL map position: ' + '; '.join(wrong))
        return 1
    print('PASS map position: DOS follows Paul, the other releases stay at the place he left')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
