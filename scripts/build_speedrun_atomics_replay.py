#!/usr/bin/env python3
"""Link a private probe that replays the real first atomic allocation iteration."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build-root', type=Path, required=True)
    ap.add_argument('--out-dir', type=Path, required=True)
    a = ap.parse_args()
    local = a.build_root.resolve(strict=True); build = local / 'build-sdl-dune'
    source_dir = local / 'scummvm/engines/dune'
    scene, speedrun = source_dir / 'scene.cpp', source_dir / 'speedrun.cpp'
    first = ROOT / 'tests/regression/speedrun-atomics-replay-first.inc'
    start = ROOT / 'tests/regression/speedrun-atomics-replay-start.inc'
    fault = ROOT / 'tests/regression/speedrun-atomics-replay-fault.inc'
    after_pass = ROOT / 'tests/regression/speedrun-atomics-replay-after-pass.inc'
    lib, binary = build / 'engines/dune/libdune.a', build / 'scummvm'
    out = a.out_dir.resolve(); out.mkdir(parents=True, exist_ok=False)
    s = scene.read_text(); mark = s.index('\nuint GameScreen::day() const {'); end = s.rfind('\n}', 0, mark)
    if end <= s.index('void GameScreen::startNewGame()'):
        raise SystemExit('cannot locate startNewGame end')
    (out / 'scene.cpp').write_text('#define FORBIDDEN_SYMBOL_ALLOW_ALL\n#include <cstdio>\n#include <cstdlib>\n' +
                                   s[:end] + '\n' + start.read_text() + s[end:])
    s = speedrun.read_text()
    begin = '\t// A sietch by the palace (locations 2-4, taken and converted).'
    boundary = '\t// The 10 000 men with atomics (item 52).'
    planned = '\tplanFetchers();\n\tfor (uint p = 0;'
    stepped = '\t\tpassTime(1);\n\t\tplanningPeriod = p + 1;'
    after = '\n\t}\n\tif (!_world.finalAttackReady()) {'
    if any(s.count(x) != 1 for x in (begin, boundary, after, planned, stepped)):
        raise SystemExit('allocation boundaries absent or ambiguous')
    s = s.replace(begin, '\tif (!getenv("DUNE_ATOMICS_REPLAY")) {\n' + begin)
    s = s.replace(boundary, '\t}\n' + boundary)
    s = s.replace(planned, '\tplanFetchers();\n' + fault.read_text() + '\n\tfor (uint p = 0;')
    s = s.replace(stepped, stepped + '\n' + after_pass.read_text())
    s = s.replace(after, '\n' + first.read_text() + after)
    (out / 'speedrun.cpp').write_text('#define FORBIDDEN_SYMBOL_ALLOW_ALL\n#include <cstdio>\n#include <cstdlib>\n' + s)
    def dry(*args):
        return subprocess.check_output(['make', '-n', 'VERBOSE_BUILD=1', *args], cwd=build, text=True)
    for src in (scene, speedrun):
        obj = src.stem + '.o'
        result = dry('-W', str(src), 'engines/dune/' + obj)
        command = shlex.split(next(x for x in result.splitlines() if x.startswith('g++ ') and ' -c ' in x))
        flags = command[1:command.index('-c')]
        flags = [v for i, v in enumerate(flags) if v not in ('-MMD', '-MP', '-MF', '-MQ') and
                 (i == 0 or flags[i - 1] not in ('-MF', '-MQ'))]
        subprocess.run(['g++', *flags, '-c', str(out / src.name), '-o', str(out / obj)], cwd=build, check=True)
    private = out / 'libdune.a'; shutil.copyfile(lib, private)
    subprocess.run(['ar', 'rcs', str(private), str(out / 'scene.o'), str(out / 'speedrun.o')], check=True)
    result = dry('-W', 'engines/dune/libdune.a', 'scummvm')
    command = shlex.split(next(x for x in result.splitlines() if x.startswith('g++ ') and ' -o scummvm' in x and ' -c ' not in x))
    command[command.index('scummvm')] = str(out / 'scummvm')
    command[command.index('engines/dune/libdune.a')] = str(private)
    subprocess.run(command, cwd=build, check=True)
    subprocess.run(['codesign', '--force', '-s', '-', str(out / 'scummvm')], check=True)
    manifest = {'scene_source_sha256': sha(scene), 'speedrun_source_sha256': sha(speedrun),
                'start_fixture_sha256': sha(start), 'first_fixture_sha256': sha(first), 'fault_fixture_sha256': sha(fault),
                'after_pass_fixture_sha256': sha(after_pass),
                'library_sha256': sha(lib), 'engine_sha256': sha(binary), 'probe_sha256': sha(out / 'scummvm'),
                'scope': 'Restored engine state; council setup skipped; unsaved RNG is not native-equivalent.'}
    (out / 'provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
