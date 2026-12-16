#!/usr/bin/env python3
"""Check the Mixer Panel room row exists only on the DOS CD.

Floppy CS room tables have no Mixer Panel row (CD 2fa3 adds it); the
engine gates it on !_world.floppy() in GameScreen::addRoomRows. Runs the
throne-room harness script on both DOS releases and inspects the logged
"Room rows:" lines through normal engine play (no shortcut state).
"""

import argparse
import os
from pathlib import Path
import subprocess


def run_release(binary, data, script, output):
    output.mkdir(parents=True, exist_ok=False)
    frames, saves = output / "frames", output / "saves"
    frames.mkdir()
    saves.mkdir()
    ini = output / "game.ini"
    ini.write_text("[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n"
                   "dune_rng_seed=1\ndune_no_music=1\ndune_floppy_start=99\ndune_intro_start=99\n"
                   f"gfx_mode=surfacesdl\ndune_checkpoint_dir={frames}\nsavepath={saves}\ndune_input={script}\n")
    with (output / "console.log").open("w") as log:
        subprocess.run([str(binary), "-c", str(ini), "--no-fullscreen", f"--path={data}", "dune:dune"],
                       env=dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy",
                                SDL_RENDER_DRIVER="software"),
                       stdout=log, stderr=subprocess.STDOUT, timeout=150, check=True)
    text = (saves / "dune-ios.log").read_text(errors="replace")
    return [line for line in text.splitlines() if line.startswith("Room rows:")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--data-floppy", type=Path, required=True)
    parser.add_argument("--data-cd", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    script = (Path(__file__).resolve().parents[1]
              / "tests/regression/floppy-room-commands-mixer.script").resolve(strict=True)

    floppy_rows = run_release(args.binary.resolve(strict=True), args.data_floppy.resolve(strict=True),
                              script, args.output.resolve() / "floppy")
    cd_rows = run_release(args.binary.resolve(strict=True), args.data_cd.resolve(strict=True),
                          script, args.output.resolve() / "cd")

    def has_mixer(rows):
        return any("[Mixer Panel]" in line or "[Mixer Panel " in line for line in rows)

    checks = {
        "floppy throne rows logged": bool(floppy_rows),
        "floppy has no Mixer Panel row": not has_mixer(floppy_rows),
        "CD throne rows logged": bool(cd_rows),
        "CD lists Mixer Panel row": has_mixer(cd_rows),
    }
    for name, ok in checks.items():
        print(f"{name}: {'PASS' if ok else 'FAIL'}")
    print(f"floppy first rows: {floppy_rows[0] if floppy_rows else '(none)'}")
    print(f"cd first rows: {cd_rows[0] if cd_rows else '(none)'}")
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
