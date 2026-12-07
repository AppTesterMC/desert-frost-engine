#!/usr/bin/env python3
"""Replay a floppy room-command scenario or verify its existing capture directory.

Run the matching tests/regression/floppy-room-commands-CASE.script on DOS or
ScummVM. The worm scenario starts at the initial throne room. The other cases
load an unmodified native Log 1 through the globe. Supply its path with --save
when capturing an engine replay. These are private game saves, identified below.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from PIL import Image


SAVES = {
    "comm": "c2622980aeed5838238899a4999e369db648c928162742fbf659a87e361f1266",
    "pages": "f10aa928a86a1763e519fd10c0fcdeacec24c5ebc4dd916d61a66dbadf5d587c",
    "companions": "68e7f17ac32898156300efe429c03630b75bb162753ea4c277ee9adcd9d5a62a",
    "village": "224cdf96516f853f0d306fdb67b85ecc0fb43302eb30436d08e2a0875f215175",
}
ORIGINAL = {
    "village": {
        "village-sighting": "7bb8a93b867f5d2690007278e488db587747e1affaa60438827d46a9ce4d86de",
        "village-landed": "232cad12dec88b1ff18e6d50290071f202560d5e09fcb462ea3e7b89edc6cf85",
    },
    "worm": {
        "desert": "f0586320b93e82debcee0846276dc73f58d816b8653bf7c35bc53532e34273f3",
        "after-worm-click": "f0586320b93e82debcee0846276dc73f58d816b8653bf7c35bc53532e34273f3",
        "after-wait": "3a964dfd3a2adfb5fc79367df8b2ec820d3326ad2e38ae9c4563f6585dc23518",
    },
    "comm": {
        "after-cancel": "7ff0804b492900d3abcdd3ec269d49809633b706517ff62071922b4a87a5af98",
        "reopened": "c93699120516017470c594302fb514b3db73354dbdaaa676bef0445a76287719",
    },
    "pages": {
        "first-page": "b2c4c191ae19ad069e55bc4efdd322333760255d5a7d1d167e43edef62404f25",
        "next-page": "6fc45cb471580b0058145486ca45f258edb49b1693c7076e9b57a55f931299fe",
        "rewind": "b2c4c191ae19ad069e55bc4efdd322333760255d5a7d1d167e43edef62404f25",
        "next-again": "6fc45cb471580b0058145486ca45f258edb49b1693c7076e9b57a55f931299fe",
        "canceled": "1c077ba5233efd1cafece3f63f69b137c5ebcb2f68091a4a96662584413ad04f",
    },
    "companions": {
        "desert-party": "05a1cc6f3115bb31f17519b1039b9905badfe90a06aa1f3479bf92b56a8d0326",
        "stilgar": "c5153fbb6a154e97547d7c80ef87196d857d6ee0958de7e6668cc7d8982fab95",
        "party-again": "05a1cc6f3115bb31f17519b1039b9905badfe90a06aa1f3479bf92b56a8d0326",
        "chani": "c5153fbb6a154e97547d7c80ef87196d857d6ee0958de7e6668cc7d8982fab95",
    },
}
VGA = bytes(i >> 2 for i in range(256))


def command_strip(path, glyphs_only):
    with Image.open(path) as image:
        if image.size != (320, 200):
            raise ValueError(f"{path} is not a native 320x200 frame")
        image = image.convert("RGB")
    if not glyphs_only:
        return image.crop((97, 160, 225, 199)).tobytes().translate(VGA)
    # DOS retains the selected command's inverse highlight after the pointer
    # moves away. The companion test compares the five labels and their order.
    result = bytearray()
    for y in range(160, 199, 8):
        row = image.crop((97, y, 225, y + 7))
        background = max(row.getcolors(row.width * row.height))[1]
        data = row.tobytes()
        result.extend(pixel != background for pixel in zip(data[::3], data[1::3], data[2::3]))
    return result


def capture(args, output):
    binary = args.binary.resolve(strict=True)
    data = args.data.resolve(strict=True)
    if args.case in SAVES:
        if not args.save or hashlib.sha256(args.save.read_bytes()).hexdigest() != SAVES[args.case]:
            raise ValueError(f"{args.case} requires native Log 1 with SHA-256 {SAVES[args.case]}")
    output.mkdir(parents=True, exist_ok=False)
    frames, saves = output / "frames", output / "saves"
    frames.mkdir()
    saves.mkdir()
    if args.save:
        shutil.copyfile(args.save, saves / "DUNE21S1.SAV")
    script = Path(__file__).resolve().parents[1] / "tests/regression" / f"floppy-room-commands-{args.case}.script"
    ini = output / "game.ini"
    ini.write_text("[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n"
                   "dune_rng_seed=1\ndune_no_music=1\ndune_floppy_start=99\ndune_intro_start=99\n"
                   f"gfx_mode=surfacesdl\ndune_checkpoint_dir={frames}\nsavepath={saves}\ndune_input={script}\n")
    with (output / "console.log").open("w") as log:
        subprocess.run([binary, "-c", ini, "--no-fullscreen", f"--path={data}", "dune:dune"],
                       env=dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software"),
                       stdout=log, stderr=subprocess.STDOUT, timeout=215 if args.case == "village" else 150, check=True)
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=ORIGINAL)
    parser.add_argument("directory", type=Path, help="frames to verify, or new output directory with --binary")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if bool(args.binary) != bool(args.data):
        parser.error("--binary and --data must be supplied together")
    directory = args.directory.resolve()
    frames = capture(args, directory) if args.binary else directory
    passed = True
    for name, expected in ORIGINAL[args.case].items():
        actual = hashlib.sha256(command_strip(frames / (name + ".png"), args.case in ("companions", "village"))).hexdigest()
        print(f"{name}: {'PASS' if actual == expected else 'FAIL'} {actual}")
        passed &= actual == expected
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
