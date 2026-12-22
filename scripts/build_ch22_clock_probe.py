#!/usr/bin/env python3
"""Link an isolated read-only chapter-22 checkpoint clock observer."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--build-root', type=Path, required=True)
    ap.add_argument('--out-dir', type=Path, required=True)
    a = ap.parse_args()
    root = a.build_root.resolve(strict=True)
    build = root / 'build-sdl-dune'
    src = root / 'scummvm/engines/dune'
    out = a.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    scene = (src / 'scene.cpp').read_text()
    harness = (src / 'harness.cpp').read_text()
    decl = ('extern const byte *clockProbeState;\nextern const uint32 *clockProbeStart;\n'
            'extern uint clockProbeMode;\n')
    defs = ('const byte *clockProbeState = nullptr;\nconst uint32 *clockProbeStart = nullptr;\n'
            'uint clockProbeMode = 0;\n')
    if scene.count('namespace Dune {') != 1 or harness.count('namespace Dune {') != 1:
        raise SystemExit('unexpected namespace layout')
    scene = scene.replace('namespace Dune {', 'namespace Dune {\n' + decl, 1)
    harness = harness.replace('namespace Dune {', 'namespace Dune {\n' + defs, 1)
    marker = 'void GameScreen::update() {'
    if scene.count(marker) != 1:
        raise SystemExit('update marker missing')
    scene = scene.replace(marker, marker + '\n\tclockProbeState = _state.vars; clockProbeStart = &_clockStart; clockProbeMode = (uint)_mode;', 1)
    marker = '\t\t\twriteCheckpoint(system, step.name);'
    if harness.count(marker) != 1:
        raise SystemExit('checkpoint marker missing')
    log = ('\n\t\t\tif (g_harness.log && clockProbeState && clockProbeStart) {\n'
           '\t\t\t\tg_harness.log->line(Common::String::format("CLOCKPROBE %s clock=%u mode=%u now=%u clockStart=%u", '
           'step.name.c_str(), (uint)(clockProbeState[2] | (clockProbeState[3] << 8)), '
           'clockProbeMode, system->getMillis(), *clockProbeStart));\n'
           '\t\t\t\tCommon::DumpFile state;\n'
           '\t\t\t\tif (state.open(Common::Path(g_harness.output).appendComponent(step.name + ".clock.ds.bin"), true))\n'
           '\t\t\t\t\tstate.write(clockProbeState, 4718);\n'
           '\t\t\t}')
    harness = harness.replace(marker, marker + log, 1)
    (out / 'scene.cpp').write_text(scene)
    (out / 'harness.cpp').write_text(harness)

    def dry(*args):
        return subprocess.check_output(['make', '-n', 'VERBOSE_BUILD=1', *args], cwd=build, text=True)

    for name in ('scene', 'harness'):
        target = src / (name + '.cpp')
        result = dry('-W', str(target), 'engines/dune/' + name + '.o')
        cmd = shlex.split(next(x for x in result.splitlines() if x.startswith('g++ ') and ' -c ' in x))
        flags = cmd[1:cmd.index('-c')]
        flags = [v for i, v in enumerate(flags) if v not in ('-MMD', '-MP', '-MF', '-MQ') and
                 (i == 0 or flags[i - 1] not in ('-MF', '-MQ'))]
        subprocess.run(['g++', *flags, '-c', str(out / (name + '.cpp')), '-o', str(out / (name + '.o'))], cwd=build, check=True)
    lib = build / 'engines/dune/libdune.a'
    private = out / 'libdune.a'
    shutil.copyfile(lib, private)
    subprocess.run(['ar', 'rcs', str(private), str(out / 'scene.o'), str(out / 'harness.o')], check=True)
    result = dry('-W', 'engines/dune/libdune.a', 'scummvm')
    cmd = shlex.split(next(x for x in result.splitlines() if x.startswith('g++ ') and ' -o scummvm' in x and ' -c ' not in x))
    cmd[cmd.index('scummvm')] = str(out / 'scummvm')
    cmd[cmd.index('engines/dune/libdune.a')] = str(private)
    subprocess.run(cmd, cwd=build, check=True)
    subprocess.run(['codesign', '--force', '-s', '-', str(out / 'scummvm')], check=True)
    meta = {'scene_source_sha256': sha(src / 'scene.cpp'), 'harness_source_sha256': sha(src / 'harness.cpp'),
            'library_sha256': sha(lib), 'engine_sha256': sha(build / 'scummvm'),
            'probe_sha256': sha(out / 'scummvm'), 'probe_builder_sha256': sha(Path(__file__)),
            'scope': 'Read-only clock at checkpoint; mode is the value at the last scene update.'}
    (out / 'provenance.json').write_text(json.dumps(meta, indent=2) + '\n')
    print(json.dumps(meta, indent=2))


if __name__ == '__main__':
    main()
