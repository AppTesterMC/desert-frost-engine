#!/usr/bin/env python3
"""Plays ScummVM on an iOS simulator with real touches.

  ios_touch.py APP_BUNDLE STEPS_FILE OUT_FOLDER [--data NAME=FOLDER ...]
               [--ini FILE] [--keep-container | --reset-container] [--keep-running] [--shutdown]

Installs APP_BUNDLE (from build_dune_scummvm_ios_simulator.sh) on the device
"Claude Dune" (iPhone 14 Pro, iOS 16.4; made if missing, booted without a
window), copies each FOLDER to Documents/NAME in the app's container, writes
the settings and runs the steps with the UI test in ios_touch/. The app's
existing container is preserved by default. --reset-container uninstalls it
first and deletes its container and saves. The app is stopped at the end so
its original configuration can be restored.

Sound is always muted. ScummVM's iOS port keeps its settings in the file
Documents/Preferences (not scummvm.ini): the script writes it, with the
volumes at zero, and fails the run if the engine's log reports sound on.

One step per line, # starts a comment. A position is "X Y" in pixels of the
game's picture (0-319, 0-199) or "pt X Y" in points of the screen.

  launch ARGS...              start the app (ARGS as for ScummVM; paths are
                              relative to Documents, written with a leading /)
  terminate | home | activate (activate brings the app back)
  rotate portrait|landscape-left|landscape-right
  tap P | double-tap P
  two-finger-tap P            right button in ScummVM
  two-finger-double-tap P     Escape in ScummVM
  long-press P [MS]           default 800
  drag P P [MS]               default 500
  two-finger-drag P P [MS]    down: ScummVM's main menu
  wait MS
  wait-log SECONDS TEXT       until the engine's log shows TEXT (after what the
                              previous wait-log matched); fails otherwise
  picture NAME                OUT_FOLDER/NAME.png, the whole screen, upright
  rect X Y W H                the picture's rectangle in points (else computed
                              before each touch from the frame of ScummVM's view)
  tree                        OUT_FOLDER/tree.log, the app's elements
  game-size W H               if the picture is not 320x200

A tap clicks under the finger, as the engine asks (scripts/patches/0002 lets the
iOS backend hear it). In an app without that patch a tap clicks where the
pointer is; there, pass --ini with a file that holds
  [scummvm]
  touch_mode_2d_games=direct

ios_touch/first-start.steps is a check: a fresh install, the game started from
ScummVM's launcher, and a tap that must open Leto's talk. How to run it is
written in that file.

The keyboard: a game started from the command line has none. Turning the phone
to portrait opens it and moves the picture up; landscape closes it.

OUT_FOLDER gets the pictures, run.log (each step with its time and the point
touched), dune-ios.log (the engine), scummvm.log and test.log (xcodebuild).
The UI test is cached under $DUNE_IOS_TOUCH_ROOT (default
$TMPDIR/dune-ios-touch) and rebuilt when its sources change. OUT_FOLDER must
be empty; existing simulator Documents folders are never replaced.
"""

import argparse
import configparser
import contextlib
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(HERE, "ios_touch")
BUNDLE = "org.scummvm.scummvm"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-16-4"
TYPE = "com.apple.CoreSimulator.SimDeviceType.iPhone-14-Pro"
SILENCE = {"mute": "true", "music_volume": "0", "sfx_volume": "0", "speech_volume": "0"}


def run(*command, check=True):
    result = subprocess.run(command, capture_output=True, text=True)
    if check and result.returncode:
        sys.exit("failed: %s\n%s" % (" ".join(command), result.stderr.strip()))
    return result.stdout.strip()


def device(name):
    listed = json.loads(run("xcrun", "simctl", "list", "devices", "-j"))["devices"]
    for entry in listed.get(RUNTIME, []):
        if entry["name"] == name:
            return entry["udid"]
    return run("xcrun", "simctl", "create", name, TYPE, RUNTIME)


def build_test(udid, root):
    """build-for-testing, once; returns the .xctestrun file."""
    digest = hashlib.sha256()
    for path in sorted(glob.glob(os.path.join(PROJECT, "**", "*"), recursive=True)):
        if os.path.isfile(path) and "xcuserdata" not in path:
            with open(path, "rb") as source:
                digest.update(source.read())
    # Never remove the user-supplied root: use a content-addressed child.
    root = os.path.join(root, "dune-ios-touch-builds", digest.hexdigest())
    stamp = os.path.join(root, "stamp")
    found = glob.glob(os.path.join(root, "Build", "Products", "*.xctestrun"))
    if found and os.path.exists(stamp):
        with open(stamp) as source:
            if source.read() == digest.hexdigest():
                return found[0]
    os.makedirs(root, exist_ok=True)
    log = os.path.join(root, "build.log")
    print("Building the UI test...", flush=True)
    with open(log, "w") as output:
        status = subprocess.run(
            ["xcodebuild", "build-for-testing", "-project", os.path.join(PROJECT, "TouchPlayer.xcodeproj"),
             "-scheme", "TouchPlayer", "-destination", "id=" + udid, "-derivedDataPath", root, "-jobs", "4"],
            stdout=output, stderr=subprocess.STDOUT).returncode
    if status:
        sys.exit("the UI test did not build; see " + log)
    with open(stamp, "w") as out:
        out.write(digest.hexdigest())
    return glob.glob(os.path.join(root, "Build", "Products", "*.xctestrun"))[0]


def write_ini(path, source=None):
    """path: source (or what is there), with the sound switched off."""
    ini = configparser.RawConfigParser(strict=False)
    ini.optionxform = str
    ini.read(source or path)
    if not ini.has_section("scummvm"):
        ini.add_section("scummvm")
    for section in ini.sections():
        for key, value in SILENCE.items():
            # A game's own section would override [scummvm].
            if section == "scummvm" or ini.has_option(section, key):
                ini.set(section, key, value)
    with open(path, "w") as out:
        ini.write(out, space_around_delimiters=False)
    return ini


def document_path(documents, name):
    """Resolve a simulator config path without leaving its Documents folder."""
    base = os.path.realpath(documents)
    result = os.path.realpath(os.path.join(base, name.lstrip('/')))
    if result == base or os.path.commonpath((base, result)) != base:
        raise ValueError('config path escapes simulator Documents: ' + name)
    return result


@contextlib.contextmanager
def temporary_settings():
    originals = {}

    def silence(path, source=None):
        if path not in originals:
            if os.path.exists(path):
                with open(path, 'rb') as previous:
                    originals[path] = previous.read()
            else:
                originals[path] = None
        return write_ini(path, source)

    try:
        yield silence
    finally:
        for path, content in originals.items():
            if content is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, 'wb') as previous:
                    previous.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("app")
    parser.add_argument("steps")
    parser.add_argument("out")
    parser.add_argument("--data", action="append", default=[], metavar="NAME=FOLDER")
    parser.add_argument("--ini", help="settings for Documents/Preferences")
    container_mode = parser.add_mutually_exclusive_group()
    container_mode.add_argument("--keep-container", action="store_true", help="preserve the existing container (default)")
    container_mode.add_argument("--reset-container", action="store_true", help="uninstall the app and delete its container and saves")
    parser.add_argument("--keep-running", action="store_true", help="currently unavailable while preserving settings")
    parser.add_argument("--shutdown", action="store_true", help="shut the device down afterwards")
    parser.add_argument("--device", default="Claude Dune")
    parser.add_argument("--timeout", type=int, default=900, help="seconds for the steps")
    args = parser.parse_args()

    if args.keep_running:
        parser.error('--keep-running is unavailable while preserving simulator settings')

    data_items = []
    for item in args.data:
        name, _, folder = item.partition("=")
        if not name or "/" in name or name in (".", "..", "Savegames", "Preferences") or not os.path.isdir(folder):
            parser.error("--data needs a non-reserved NAME=FOLDER: " + item)
        data_items.append((name, folder))

    begun = time.time()
    out = os.path.abspath(args.out)
    if os.path.isdir(out) and os.listdir(out):
        parser.error("OUT_FOLDER must be empty; existing files are preserved")
    os.makedirs(out, exist_ok=True)

    udid = device(args.device)
    run("xcrun", "simctl", "boot", udid, check=False)  # it may be booted already
    run("xcrun", "simctl", "bootstatus", udid, "-b")
    if args.reset_container:
        run("xcrun", "simctl", "uninstall", udid, BUNDLE, check=False)
    else:
        run("xcrun", "simctl", "terminate", udid, BUNDLE, check=False)
    run("xcrun", "simctl", "install", udid, os.path.abspath(args.app))
    documents = os.path.join(run("xcrun", "simctl", "get_app_container", udid, BUNDLE, "data"), "Documents")
    os.makedirs(os.path.join(documents, "Savegames"), exist_ok=True)

    for name, folder in data_items:
        target = os.path.join(documents, name)
        if os.path.lexists(target):
            sys.exit("--data destination already exists; preserved: " + target)
        shutil.copytree(folder, target)

    with temporary_settings() as silence:
        try:
            return run_test(args, parser, documents, out, udid, begun, silence)
        finally:
            # Stop even after a timeout or exception, before restoring settings.
            run("xcrun", "simctl", "terminate", udid, BUNDLE, check=False)


def run_test(args, parser, documents, out, udid, begun, silence):
    steps = os.path.abspath(args.steps)
    ini = silence(document_path(documents, "Preferences"), args.ini and os.path.abspath(args.ini))
    # Any other settings file a launch step names must be silent too.
    with open(steps) as source:
        for line in source:
            words = line.split()
            if words[:1] != ["launch"]:
                continue
            for i, word in enumerate(words):
                name = words[i + 1] if word == "-c" and i + 1 < len(words) else \
                    word[len("--config="):] if word.startswith("--config=") else None
                if name:
                    try:
                        config = document_path(documents, name)
                    except ValueError as exc:
                        parser.error(str(exc))
                    silence(config)

    engine_log = os.path.join(documents, "Savegames", "dune-ios.log")
    system_log = os.path.join(documents, "scummvm.log")
    for old in (engine_log, system_log):
        if os.path.exists(old):
            shutil.move(old, os.path.join(out, 'previous-' + os.path.basename(old)))

    root = os.path.abspath(os.environ.get("DUNE_IOS_TOUCH_ROOT") or
                           os.path.join(tempfile.gettempdir(), "dune-ios-touch"))
    xctestrun = build_test(udid, root)
    results_root = os.path.join(root, "dune-ios-touch-results")
    os.makedirs(results_root, exist_ok=True)
    result_dir = tempfile.mkdtemp(prefix="run-", dir=results_root)

    env = dict(os.environ, TEST_RUNNER_DUNE_STEPS=steps, TEST_RUNNER_DUNE_OUT=out,
               TEST_RUNNER_DUNE_LOG=engine_log, TEST_RUNNER_DUNE_BUNDLE=BUNDLE)
    if ini.get("scummvm", "aspect_ratio", fallback="true").lower() == "false":
        env["TEST_RUNNER_DUNE_ASPECT"] = "1.6"
    testing = time.time()
    try:
        with open(os.path.join(out, "test.log"), "w") as output:
            try:
                status = subprocess.run(
                    ["xcodebuild", "test-without-building", "-xctestrun", xctestrun, "-destination", "id=" + udid,
                     "-resultBundlePath", os.path.join(result_dir, "result.xcresult"),
                     "-collect-test-diagnostics", "never"],
                    env=env, stdout=output, stderr=subprocess.STDOUT, timeout=args.timeout).returncode
            except subprocess.TimeoutExpired:
                status = 124
    finally:
        shutil.rmtree(result_dir)

    if not args.keep_running:
        run("xcrun", "simctl", "terminate", udid, BUNDLE, check=False)
    for source in (engine_log, system_log):
        if os.path.exists(source):
            shutil.copy(source, out)
    for log in glob.glob(os.path.join(out, "dune-ios*.log")):
        with open(log, errors="replace") as source:
            if any(line.startswith("Audio:") and "mute=no" in line for line in source):
                status = status or 3
                print("SOUND WAS ON according to " + log)
    if args.shutdown:
        run("xcrun", "simctl", "shutdown", udid, check=False)
    print("%s in %.0f s (test %.0f s): %s" %
          ("Done" if status == 0 else "FAILED (%d), see run.log and test.log" % status,
           time.time() - begun, time.time() - testing, out))
    return 0 if status == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
