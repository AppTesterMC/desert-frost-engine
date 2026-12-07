#!/usr/bin/env python3
"""Check a watched floppy ending against the original Liet Kynes animation sequence.

Pass a directory of numbered pose-*.png screenshots from a single ending hold,
or capture one with --binary, --data and a new output directory.
The DOS original selected lively bank 3. Other banks are legitimate outcomes in
normal play, so use a seeded replay which exercises bank 3 for this regression.
"""
import argparse
import hashlib
import os
import subprocess
from pathlib import Path

from PIL import Image


# Full 320x200 original frames from the passive DES-271 recording. The native
# cursor in each 103F memory capture identifies KYNE.HSQ bank 3 frames 5/17/19.
# Digest the RGB bytes after truncating every DAC channel to VGA six-bit depth.
ORIGINAL = (
    (171000, 5, "8ecad72bda8329b5f8780bbe422280d3363cc7ff9e878c66f10b80154c20d9a1"),
    (172000, 17, "76150cd9613024185b7b6836e81fdb48d9411221e92f5c71cc61aa13356cf25c"),
    (173000, 19, "436451d8348350a9de6c871b5ec5d1af8246e5d387cf1a6d84075b8b45937ed1"),
)
VGA = bytes(value >> 2 for value in range(256))


def capture(binary, data, output):
    output.mkdir(parents=True, exist_ok=False)
    frames = output / "frames"
    saves = output / "saves"
    frames.mkdir()
    saves.mkdir()
    script = output / "input.script"
    # Advance the existing assisted ending setup to its automatic slideshow.
    # After the dialogue, sample the passive presentation without further clicks.
    script.write_text(
        "wait 15000\n" + "click left 160 80\nwait 300\n" * 23
        + "wait 62000\n"
        + "".join(f"wait 55\ncheckpoint pose-{i:03d}\n" for i in range(225))
        + "quit\n"
    )
    config = output / "game.ini"
    config.write_text(
        "[scummvm]\ndune_rng_seed=1\ndune_no_music=1\ndune_floppy_start=99\n"
        "dune_story_setup=ending-credits\ndune_scene_scripts=1\ndune_speedrun_watch=100\n"
        "dune_exit_after_ending=0\ngfx_mode=surfacesdl\n"
        f"dune_checkpoint_dir={frames}\nsavepath={saves}\ndune_input={script}\n"
    )
    with (output / "engine.log").open("w") as log:
        subprocess.run(
            [binary, "-c", config, "--no-fullscreen", f"--path={data}", "dune:dune"],
            env=dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software"),
            stdout=log, stderr=subprocess.STDOUT, timeout=180, check=True,
        )
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path, help="existing screenshots or a new output directory for capture")
    parser.add_argument("--binary", type=Path, help="ScummVM Dune executable for a new seeded playback")
    parser.add_argument("--data", type=Path, help="original DOS floppy data directory")
    args = parser.parse_args()
    if bool(args.binary) != bool(args.data):
        parser.error("--binary and --data must be supplied together")
    frames = args.frames.resolve()
    if args.binary:
        frames = capture(args.binary.resolve(strict=True), args.data.resolve(strict=True), frames)
    paths = sorted(frames.glob("pose-*.png"), key=lambda path: int(path.stem.split("-")[-1]))
    if not paths:
        parser.error("No numbered pose screenshots in the frames directory")
    targets = iter(ORIGINAL)
    target = next(targets)
    for path in paths:
        with Image.open(path) as image:
            if image.size != (320, 200):
                parser.error(f"Expected a native 320x200 screenshot in {path}")
            pixels = image.convert("RGB").tobytes().translate(VGA)
        if hashlib.sha256(pixels).hexdigest() == target[2]:
            print(f"{target[0]} ms, KYNE group 3 frame {target[1]} matches {path.name} at all 64000 VGA pixels")
            target = next(targets, None)
            if target is None:
                return 0
    print(f"Missing original KYNE group 3 frame {target[1]} in playback order")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
