#!/usr/bin/env python3
"""Replay a floppy room-command scenario or verify its existing capture directory.

Run the matching tests/regression/floppy-room-commands-CASE.script on DOS or
ScummVM. The worm scenario starts at the initial throne room. The other cases
load an unmodified native Log 1 through the globe. Supply its path with --save
when capturing an engine replay. The save-clock scenario also needs --second-save
for its second occupied slot. These are private game saves, identified below.
The Jessica test also takes the original day-route-v1/ch13.full.script via
--chapter-script. It walks the full chapter and saves the result through the globe.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from PIL import Image
from dune_save_patch import unpack


SAVES = {
    "save-clock": "fc5e14581f2216dc5441d605d48d50cac4cc6c4f70219e5d6dc59508648b6e49",
    "person-hit": "d8f88cf2010b78723589dc66c601a98861828898ab04fbdc60ba143ec908ada8",
    "book": "f10aa928a86a1763e519fd10c0fcdeacec24c5ebc4dd916d61a66dbadf5d587c",
    "map-flight": "da24ac745b2f8a0f5862eda2bc596256d731225a1315e62a1f435732bac5d12b",
    "exterior": "da24ac745b2f8a0f5862eda2bc596256d731225a1315e62a1f435732bac5d12b",
    "jessica": "47c3f8627e352539ee68f9c68d227dc7990f6673b114de6e1359e849a5d06b84",
    "comm": "c2622980aeed5838238899a4999e369db648c928162742fbf659a87e361f1266",
    "pages": "f10aa928a86a1763e519fd10c0fcdeacec24c5ebc4dd916d61a66dbadf5d587c",
    "companions": "68e7f17ac32898156300efe429c03630b75bb162753ea4c277ee9adcd9d5a62a",
    "village": "224cdf96516f853f0d306fdb67b85ecc0fb43302eb30436d08e2a0875f215175",
}
ORIGINAL = {
    "save-clock": {
        "save-rows": "8da17a2574fe6edb944cf99ae84ea6aa62e347f9994fe730a49825a04f279f69",
        "load-rows": "679a6274cba7a8a7248532b3745e051371037d77d86b42e8437f336e1b6af1c8",
    },
    "person-hit": {
        "left-edge": "8b39b51d9542c7f2eb7cee5200cc09d550c87a3814fcb1d696d187a565bd6ed3",
        "past-right": "8b39b51d9542c7f2eb7cee5200cc09d550c87a3814fcb1d696d187a565bd6ed3",
        "top-edge": "8b39b51d9542c7f2eb7cee5200cc09d550c87a3814fcb1d696d187a565bd6ed3",
        "past-bottom": "8b39b51d9542c7f2eb7cee5200cc09d550c87a3814fcb1d696d187a565bd6ed3",
        "inside-top-left": "25ae659601d876699e182f39ec2452515ad48940419a9704bef6fd6b79aaa7b9",
        "after-stop": "8b39b51d9542c7f2eb7cee5200cc09d550c87a3814fcb1d696d187a565bd6ed3",
        "inside-bottom-right": "25ae659601d876699e182f39ec2452515ad48940419a9704bef6fd6b79aaa7b9",
    },
    "book": {
        "early-cover": "e867a7bc685963e90555569e6cc66e241e69d8e532a7efb55816a022cb6f9bed",
        "early-spice": "e867a7bc685963e90555569e6cc66e241e69d8e532a7efb55816a022cb6f9bed",
        "early-fremen": "e867a7bc685963e90555569e6cc66e241e69d8e532a7efb55816a022cb6f9bed",
        "early-politics": "2b6afefa5f20c07c9d71a1efa26eb83e88c9fe88c02d9e5ddac0f277a779c860",
        "late-cover": "ce36389a910af841806b5146e48d8650760affe409fafeab755c5c6dd4e47888",
        "late-spice": "22c7ed15dfc55b39abb69962d97fee87b7c4f08d0b659e0def59e59fb365e78b",
        "late-fremen": "7abfb2fb29878e25ebb1d9cfa4bcfb3da405d836bdb3dab6ba7cfdd6855fe335",
        "late-politics": "39f12d438c999bb4e33f678088f3efa37bbe4046fe54bf2a92f0c02f3005d56d",
    },
    "map-flight": {
        "palace-map": "e29b456928b931754e6414520eb1b8ae6aa1ff260143f92cabc3217d88276b99",
        "palace-try": "e29b456928b931754e6414520eb1b8ae6aa1ff260143f92cabc3217d88276b99",
        "sietch-map": "323b7bf70fa54c6aa5d1a4ed21dd6bd31397f805f6069b3aa388f9f7451f049a",
        "sietch-try": "1268f47942f0528de29e49a31a872d2dd70a3b048cb2fe05d4a9ca7389fbe285",
    },
    "exterior": {
        "exterior": "0fd7678a15427ce65a8fd399f4757dfdbcf2d2ee79666c22813032c1a09c7214",
        "aircraft": "a55972f55d439b90951ad72e10f824f61cf82a0bebf1c11fae9be9f1374f3010",
        "cancel": "0fd7678a15427ce65a8fd399f4757dfdbcf2d2ee79666c22813032c1a09c7214",
        "enter": "e1745a6b77f4c1c15919b7289cf86f16ef44c5c523d5b5a5e5a0ed1f4c857696",
        "interior": "e1745a6b77f4c1c15919b7289cf86f16ef44c5c523d5b5a5e5a0ed1f4c857696",
    },
    "village": {
        "village-sighting": "7bb8a93b867f5d2690007278e488db587747e1affaa60438827d46a9ce4d86de",
        "village-landed": "232cad12dec88b1ff18e6d50290071f202560d5e09fcb462ea3e7b89edc6cf85",
    },
    "jessica": {
        "c13-05-l2": "25ae659601d876699e182f39ec2452515ad48940419a9704bef6fd6b79aaa7b9",
        "c13-05-l3": "25ae659601d876699e182f39ec2452515ad48940419a9704bef6fd6b79aaa7b9",
        "c13-08-corridor": "06edc73122bbd3a4dc9f87a41fb83c6940966cb8fc56e731850b58c671df401e",
        "c13-10-room11": "9bd9ec5c7c0bfa0ecf599914487c1b8dbdaddb9bb5e4ef6ae4bf3110494200ee",
        "c13-13-room11": "6fdce4188358587e836279d8164fa0ff46fc07ed5d89eef3de28918c9fcca05e",
        "c13-18-room11": "011880309351f5b5b52b46bde3c8db63caba4ae732f308070b71b6bfb3b3b1cd",
        "ch13-99-end": "011880309351f5b5b52b46bde3c8db63caba4ae732f308070b71b6bfb3b3b1cd",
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
    if args.case == "save-clock":
        if not args.second_save or hashlib.sha256(args.second_save.read_bytes()).hexdigest() != (
                "bb1c4e91d82536a55be53fefcdb4d56893c93e0b3bae36eedb7e4f43f16e2d09"):
            raise ValueError("The save-clock check requires the native day 11, 7.30 p.m. Log 2 via --second-save")
    if args.case == "jessica":
        if not args.chapter_script or hashlib.sha256(args.chapter_script.read_bytes()).hexdigest() != (
                "93f33a8f8e61420702508ee7ce61eede487d92b563ccefe7ed6ef0f61e4cb43f"):
            raise ValueError("The Jessica scenario requires the original day-route-v1/ch13.full.script")
        script = args.chapter_script.resolve()
    else:
        script = Path(__file__).resolve().parents[1] / "tests/regression" / f"floppy-room-commands-{args.case}.script"
    output.mkdir(parents=True, exist_ok=False)
    frames, saves = output / "frames", output / "saves"
    frames.mkdir()
    saves.mkdir()
    if args.save:
        shutil.copyfile(args.save, saves / "DUNE21S1.SAV")
    if args.case == "save-clock":
        shutil.copyfile(args.second_save, saves / "DUNE21S2.SAV")
    ini = output / "game.ini"
    ini.write_text("[scummvm]\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\n"
                   "dune_rng_seed=1\ndune_no_music=1\ndune_floppy_start=99\ndune_intro_start=99\n"
                   f"gfx_mode=surfacesdl\ndune_checkpoint_dir={frames}\nsavepath={saves}\ndune_input={script}\n")
    with (output / "console.log").open("w") as log:
        subprocess.run([binary, "-c", ini, "--no-fullscreen", f"--path={data}", "dune:dune"],
                       env=dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software"),
                       stdout=log, stderr=subprocess.STDOUT, timeout={"jessica": 360, "village": 215}.get(args.case, 150), check=True)
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=ORIGINAL)
    parser.add_argument("directory", type=Path, help="frames to verify, or new output directory with --binary")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--second-save", type=Path, help="native Log 2 for the save-clock test")
    parser.add_argument("--chapter-script", type=Path)
    args = parser.parse_args()
    if bool(args.binary) != bool(args.data):
        parser.error("--binary and --data must be supplied together")
    directory = args.directory.resolve()
    frames = capture(args, directory) if args.binary else directory
    passed = True
    for name, expected in ORIGINAL[args.case].items():
        masks = args.case in ("companions", "village", "jessica", "exterior")
        if args.case == "person-hit" and name.startswith("inside-"):
            masks = True  # Native talk keeps an inverse selection.
        actual = hashlib.sha256(command_strip(frames / (name + ".png"), masks)).hexdigest()
        print(f"{name}: {'PASS' if actual == expected else 'FAIL'} {actual}")
        passed &= actual == expected
    if args.case == "book":
        # The disabled clicks leave the entire day-one cover intact. Each
        # later selection shows a distinct page, as does day-one politics.
        views = {}
        for name in ORIGINAL["book"]:
            with Image.open(frames / (name + ".png")) as image:
                views[name] = image.convert("RGB").crop((0, 0, 320, 152)).tobytes().translate(VGA)
        correct = (views["early-cover"] == views["early-spice"] == views["early-fremen"]
                   and views["early-cover"] != views["early-politics"]
                   and len({views[name] for name in views if name.startswith("late-")}) == 4)
        print(f"book pages: {'PASS' if correct else 'FAIL'}")
        passed &= correct
    if args.case == "jessica" and args.binary:
        ds = unpack((directory / "saves/DUNE21S1.SAV").read_bytes())[-4718:]
        # Native chapter 13 ends in room 11 with Thufir following, Jessica
        # and Gurney staying, and the story advanced to 0x25.
        state = (ds[0x2a], ds[0x0b], int.from_bytes(ds[0x10:0x12], "little"),
                 ds[0xff7], ds[0x1007], ds[0x1027])
        correct = state == (0x25, 11, 4, 0x22, 0x62, 0x20)
        print(f"chapter save: {'PASS' if correct else 'FAIL'} {state}")
        passed &= correct
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
