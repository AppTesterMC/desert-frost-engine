#!/usr/bin/env python3
"""Build a private, instrumented shipment-world probe from an existing SDL build.

Run only when that build root is idle. No production source or build object is
modified. The probe stages test values and must never be treated as a campaign.
Run the probe once per release with DUNE_SHIPMENT_PROBE_OUT set to an output
text path and DUNE_SHIPMENT_PROBE_DS to the supplied original RAM checkpoint.
Select the corresponding DOS floppy or CD data directory and skip the intro;
then pass both outputs to check_shipment_world_probe.py.
"""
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
    ap.add_argument('--build-root', type=Path, required=True, help='local root containing scummvm and build-sdl-dune')
    ap.add_argument('--out-dir', type=Path, required=True, help='new directory for probe and provenance')
    ap.add_argument('--fixture', type=Path, default=ROOT / 'tests/regression/shipment-world-probe.inc')
    args = ap.parse_args()
    local = args.build_root.resolve(strict=True)
    build, source = local / 'build-sdl-dune', local / 'scummvm/engines/dune/scene.cpp'
    lib = build / 'engines/dune/libdune.a'
    binary = build / 'scummvm'
    fixture = args.fixture.resolve(strict=True)
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    text = source.read_text()
    mark = text.index('\nuint GameScreen::day() const {')
    end = text.rfind('\n}', 0, mark)
    if end <= text.index('void GameScreen::startNewGame()'):
        raise SystemExit('cannot locate end of GameScreen::startNewGame')
    generated = output / 'scene.cpp'
    generated.write_text('#define FORBIDDEN_SYMBOL_ALLOW_ALL\n#include <cstdio>\n#include <cstdlib>\n' +
                         text[:end] + '\n' + fixture.read_text() + text[end:])
    def dry(*args):
        return subprocess.check_output(['make', '-n', 'VERBOSE_BUILD=1', *args], cwd=build, text=True)
    commands = dry('-W', str(source), 'engines/dune/scene.o')
    command = shlex.split(next(x for x in commands.splitlines() if x.startswith('g++ ') and ' -c ' in x))
    flags = command[1:command.index('-c')]
    flags = [v for i, v in enumerate(flags) if v not in ('-MMD', '-MP', '-MF', '-MQ') and
             (i == 0 or flags[i - 1] not in ('-MF', '-MQ'))]
    subprocess.run(['g++', *flags, '-c', str(generated), '-o', str(output / 'scene.o')], cwd=build, check=True)
    private_lib = output / 'libdune.a'
    shutil.copyfile(lib, private_lib)
    subprocess.run(['ar', 'rcs', str(private_lib), str(output / 'scene.o')], check=True)
    commands = dry('-W', 'engines/dune/libdune.a', 'scummvm')
    command = shlex.split(next(x for x in commands.splitlines() if x.startswith('g++ ') and ' -o scummvm' in x and ' -c ' not in x))
    command[command.index('scummvm')] = str(output / 'scummvm')
    command[command.index('engines/dune/libdune.a')] = str(private_lib)
    subprocess.run(command, cwd=build, check=True)
    subprocess.run(['codesign', '--force', '-s', '-', str(output / 'scummvm')], check=True)
    engine_sources = local / 'scummvm/engines/dune'
    provenance = {'scene_source_sha256': sha(source), 'story_source_sha256': sha(engine_sources / 'story.cpp'),
                  'world_source_sha256': sha(engine_sources / 'world.cpp'),
                  'world_header_sha256': sha(engine_sources / 'world.h'),
                  'speedrun_source_sha256': sha(engine_sources / 'speedrun.cpp'),
                  'scene_fixture_sha256': sha(fixture),
                  'built_library_sha256': sha(lib), 'built_engine_sha256': sha(binary),
                  'instrumented_probe_sha256': sha(output / 'scummvm'),
                  'scope': 'Staged world probe; not an uninterrupted campaign.'}
    (output / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(json.dumps(provenance, indent=2))


if __name__ == '__main__':
    main()
