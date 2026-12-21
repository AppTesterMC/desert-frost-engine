#!/usr/bin/env python3
"""Link an observational bot snapshot probe without changing the SDL build."""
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
    local = a.build_root.resolve(strict=True)
    build = local / 'build-sdl-dune'
    source = local / 'scummvm/engines/dune/speedrun.cpp'
    fixture = ROOT / 'tests/regression/speedrun-atomics-capture.inc'
    lib, binary = build / 'engines/dune/libdune.a', build / 'scummvm'
    out = a.out_dir.resolve(); out.mkdir(parents=True, exist_ok=False)
    original = source.read_text()
    marker = '\t// The 10 000 men with atomics (item 52).'
    if original.count(marker) != 1:
        raise SystemExit('allocation boundary is absent or ambiguous')
    instrumented = out / 'speedrun.cpp'
    instrumented.write_text('#define FORBIDDEN_SYMBOL_ALLOW_ALL\n#include <cstdio>\n#include <cstdlib>\n' +
                            original.replace(marker, fixture.read_text() + '\n' + marker))
    def dry(*args):
        return subprocess.check_output(['make', '-n', 'VERBOSE_BUILD=1', *args], cwd=build, text=True)
    result = dry('-W', str(source), 'engines/dune/speedrun.o')
    command = shlex.split(next(s for s in result.splitlines() if s.startswith('g++ ') and ' -c ' in s))
    flags = command[1:command.index('-c')]
    flags = [v for i, v in enumerate(flags) if v not in ('-MMD', '-MP', '-MF', '-MQ') and
             (i == 0 or flags[i - 1] not in ('-MF', '-MQ'))]
    subprocess.run(['g++', *flags, '-c', str(instrumented), '-o', str(out / 'speedrun.o')], cwd=build, check=True)
    private = out / 'libdune.a'; shutil.copyfile(lib, private)
    subprocess.run(['ar', 'rcs', str(private), str(out / 'speedrun.o')], check=True)
    result = dry('-W', 'engines/dune/libdune.a', 'scummvm')
    command = shlex.split(next(s for s in result.splitlines() if s.startswith('g++ ') and ' -o scummvm' in s and ' -c ' not in s))
    command[command.index('scummvm')] = str(out / 'scummvm')
    command[command.index('engines/dune/libdune.a')] = str(private)
    subprocess.run(command, cwd=build, check=True)
    subprocess.run(['codesign', '--force', '-s', '-', str(out / 'scummvm')], check=True)
    manifest = {'source_sha256': sha(source), 'fixture_sha256': sha(fixture), 'library_sha256': sha(lib),
                'engine_sha256': sha(binary), 'probe_sha256': sha(out / 'scummvm'),
                'scope': 'Read-only capture during an assisted engine bot run; no native parity claim.'}
    (out / 'provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
