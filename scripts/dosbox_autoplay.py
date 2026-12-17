#!/usr/bin/env python3
"""Replay native Dune input scripts in DOSBox-X through its input bridge.

The original game receives emulator mouse/keyboard events. RAM is read only
for waits and checkpoints. No game bytes or saves are patched.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import operator
from pathlib import Path
import re
import socket
import signal
import struct
import time

from dosbox_route import OPS, parse_route

KEYS = {c.upper(): i for i, c in enumerate("1234567890qwertyuiopasdfghjklzxcvbnm", 1)}
KEYS.update({f"F{i}": 36 + i for i in range(1, 13)})
KEYS.update(ESC=49, ESCAPE=49, TAB=50, BACKSPACE=51, RETURN=52, ENTER=52, SPACE=53,
            LEFT=83, UP=84, DOWN=85, RIGHT=86)
OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge}


def load_route(script: Path, release: str, chapter: int | None = None):
    text = script.read_text()
    markers = list(re.finditer(r"(?m)^# ===== Chapter (\d+)(?: [^\n]*)? =====\s*$", text))
    if chapter is not None:
        if chapter < 1:
            raise ValueError("chapter number must be positive")
        if not markers:
            raise ValueError(f"{script}: no numbered chapter sections found")
        selected = next((index for index, match in enumerate(markers)
                         if int(match.group(1)) == chapter), None)
        if selected is None:
            found = ", ".join(match.group(1) for match in markers)
            raise ValueError(f"{script}: chapter {chapter} not found (available: {found})")
        start = markers[selected].start()
        end = markers[selected + 1].start() if selected + 1 < len(markers) else len(text)
        text = text[start:end]
    elif len(markers) > 1:
        raise ValueError(f"{script}: contains multiple chapters; pass --chapter N to run one session")
    return parse_route(text, release, str(script))


class NativeDOS:
    def __init__(self, control: Path, out: Path, milestones: Path, release="floppy",
                 pause_before=4, pause_after=5, pace=100, skip_flight=0, game_ds=None):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(10)
        self.sock.connect(str(control))
        self.io = self.sock.makefile("rwb", buffering=0)
        self.out, self.milestones, self.release = out, milestones, release
        self.pause_before, self.pause_after = pause_before, pause_after
        self.pace, self.skip_flight = pace, skip_flight
        self.game_ds = game_ds
        self.histogram = Counter()
        self.started = time.monotonic()
        self.flight_since = None
        self.flight_skipped = False
        self.out.mkdir(parents=True, exist_ok=True)
        self.request("PING")

    def request(self, command):
        self.io.write((command + "\n").encode())
        reply = self.io.readline().decode().rstrip("\n")
        if not reply.startswith("OK"):
            raise RuntimeError(f"{command}: {reply or 'DOSBox-X disconnected'}")
        return reply[3:] if len(reply) > 2 else ""

    def read(self, address, count):
        return bytes.fromhex(self.request(f"READ {address:x} {count:x}"))

    def sample_ds(self):
        ds = int(self.request("DS"))
        if 0x100 <= ds < 0xa000:
            # Palace location records are stable throughout the game and
            # distinguish its DS from DOS, audio buffers and loaded images.
            places = self.read((ds << 4) + 0x100, 56)
            if places[8] == 0x20 and places[36] <= 0x30:
                self.histogram[ds] += 1
                if self.game_ds is None:
                    self.game_ds = ds

    def state(self):
        self.sample_ds()
        if self.game_ds is None:
            raise RuntimeError("the native Dune data segment has not been found")
        return self.read(self.game_ds << 4, 0x1500)

    def state_field(self, name):
        offsets = {"day_ticks": (2, 2, 0xFFFF), "room": (4, 2, 0xFFFF),
                   "talking_to": (0x14, 2, 0xFFFF), "rallied": (0x28, 1, 0xFFFF),
                   "charisma": (0x29, 1, 0xFFFF), "phase": (0x2A, 1, 0xFFFF),
                   "location": (0x114E, 2, 0xFFFF),
                   "flight": (0x11C9 if self.release == "cd" else 0x11D6, 1, 3),
                   "gameplay": (0xCE80 if self.release == "cd" else 0xF2C7, 1, 0xFF)}
        if name not in offsets:
            raise ValueError(f"unsupported game state field {name}")
        offset, width, mask = offsets[name]
        if self.game_ds is None:
            self.sample_ds()
        if self.game_ds is None:
            raise RuntimeError("the native Dune data segment has not been found")
        raw = self.read((self.game_ds << 4) + offset, width)
        value = raw[0] if width == 1 else struct.unpack_from("<H", raw)[0]
        return value & mask

    def wait_game(self, timeout_ms):
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            self.sample_ds()
            if self.game_ds is not None:
                self.log(f"Dune memory available at DS={self.game_ds:04x}")
                return
            time.sleep(0.1)
        raise TimeoutError("timed out waiting for the original Dune data segment")

    def wait_state(self, field, comparison, wanted, timeout_ms, initial=None):
        deadline = time.monotonic() + timeout_ms / 1000
        last = "unavailable"
        while time.monotonic() < deadline:
            value = self.state_field(field)
            last = value
            if initial is not None:
                if value != initial:
                    self.log(f"state field {field} changed from {initial} to {value}")
                    return value
            elif OPS[comparison](value, wanted):
                self.log(f"state condition matched: {field}={value}")
                return value
            time.sleep(0.1)
        condition = f"{field} changed from {initial}" if initial is not None else f"{field} {comparison} {wanted}"
        raise TimeoutError(f"state timeout waiting for {condition}; last value={last}")

    def skip_flight_on_event(self, timeout_ms):
        starting_location = self.state_field("location")
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            flight = self.state_field("flight")
            location = self.state_field("location")
            if flight in (1, 2):
                self.log("flight state detected; clicking the original skip-to-destination control")
                self.click("left", 160, 163)
                self.wait_state("flight", "==", 0, max(1, int((deadline - time.monotonic()) * 1000)))
                return
            if flight == 0 and location != starting_location:
                self.log("destination arrived before a skip was needed")
                return
            time.sleep(0.1)
        raise TimeoutError("timed out waiting for an in-flight state or natural destination arrival")

    def log(self, message):
        line = f"[native DOSBox-X +{time.monotonic() - self.started:.2f}s] {message}"
        print(line, flush=True)
        with self.milestones.open("a") as f:
            f.write(line + "\n")

    def wait(self, seconds, flight=True):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.sample_ds()
            if self.skip_flight and self.game_ds is not None:
                offset = 0x11c9 if self.release == "cd" else 0x11d6
                mode = self.read((self.game_ds << 4) + offset, 1)[0]
                if (mode & 3) in (1, 2):
                    if self.flight_since is None:
                        self.flight_since = time.monotonic()
                    if flight and not self.flight_skipped and time.monotonic() - self.flight_since >= self.skip_flight:
                        self.click("left", 160, 163, paced=False)
                        self.flight_skipped = True
                        self.log(f"SKIP TO DESTINATION after {self.skip_flight:g} seconds of flight")
                else:
                    self.flight_since = None
                    self.flight_skipped = False
            time.sleep(min(.1, max(0, until - time.monotonic())))

    def click(self, button, x, y, paced=True):
        if paced: self.wait(self.pause_before, flight=False)
        self.request(f"MOVE {x} {y}")
        self.wait(.05, flight=False)
        index = {"left": 0, "right": 1, "middle": 2}[button]
        self.request(f"BUTTON {index} 1")
        self.wait(.12, flight=False)
        self.request(f"BUTTON {index} 0")
        if paced: self.wait(self.pause_after, flight=False)

    def key(self, name):
        code = KEYS.get(name.upper())
        if code is None: raise ValueError(f"unsupported native key {name}")
        self.wait(self.pause_before, flight=False)
        self.request(f"KEY {code} 1")
        self.wait(.09, flight=False)
        self.request(f"KEY {code} 0")
        self.wait(self.pause_after, flight=False)

    def checkpoint(self, name):
        if Path(name).name != name: raise ValueError("checkpoint names must be plain filenames")
        data = self.state()
        info = {"runtime": "original DOSBox-X", "ds": self.game_ds,
                "phase": data[0x2a], "day": struct.unpack_from("<H", data, 2)[0] // 16 + 1,
                "room": data[4], "charisma": data[0x29], "rallied": data[0x28],
                "talking_to": struct.unpack_from("<H", data, 0x14)[0],
                "elapsed_seconds": time.monotonic() - self.started}
        (self.out / f"{name}.json").write_text(json.dumps(info, indent=2) + "\n")
        (self.out / f"{name}.ds.bin").write_bytes(self.read(self.game_ds << 4, 65536))
        self.log(f"checkpoint {name}: day {info['day']}, phase {info['phase']:#x}, charisma {info['charisma']}")

    def run(self, script, commands):
        for command in commands:
            number, line, cmd, tokens = command.number, command.source, command.op, command.args
            try:
                if cmd == "wait": self.wait(int(tokens[0]) / 1000 * self.pace / 100)
                elif cmd == "waitgame": self.wait_game(int(tokens[0]))
                elif cmd == "move": self.request(f"MOVE {int(tokens[0])} {int(tokens[1])}")
                elif cmd == "click": self.click(tokens[0], int(tokens[1]), int(tokens[2]))
                elif cmd == "key": self.key(tokens[0])
                elif cmd == "type":
                    for c in tokens[0]: self.key("SPACE" if c == " " else c)
                elif cmd == "checkpoint": self.checkpoint(tokens[0])
                elif cmd == "waitchange":
                    field, timeout = tokens
                    self.wait_state(field, "!=", 0, int(timeout), initial=self.state_field(field))
                elif cmd == "skipflight": self.skip_flight_on_event(int(tokens[0]))
                elif cmd == "waitds":
                    offset, width, op, wanted, timeout = tokens
                    deadline = time.monotonic() + int(timeout) / 1000
                    while True:
                        value_bytes = self.read((self.game_ds << 4) + int(offset, 0), 1 if width == "b" else 2)
                        value = value_bytes[0] if width == "b" else struct.unpack_from("<H", value_bytes)[0]
                        if OPS[op](value, int(wanted, 0)): break
                        if time.monotonic() >= deadline: raise TimeoutError(line)
                        self.wait(.1)
                elif cmd == "waitstate":
                    field, op, wanted, timeout = tokens
                    self.wait_state(field, op, int(wanted, 0), int(timeout))
                elif cmd == "quit": break
            except Exception as e:
                raise RuntimeError(f"{script}:{number}: {e}") from e
        self.log("input script finished; this alone does not certify a complete gameplay route")

    def close(self):
        try: self.request("QUIT")
        finally:
            self.io.close()
            self.sock.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("script", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--control", type=Path, required=True)
    p.add_argument("--milestones", type=Path, required=True)
    p.add_argument("--release", choices=("floppy", "cd"), default="floppy")
    p.add_argument("--action-pause", type=float, help="legacy: set both before/after action pauses")
    p.add_argument("--action-pause-before", type=float, default=4)
    p.add_argument("--action-pause-after", type=float, default=5)
    p.add_argument("--skip-flight-after", type=float, default=0)
    p.add_argument("--pace", type=int, default=100)
    p.add_argument("--game-ds", type=lambda s: int(s, 0))
    p.add_argument("--chapter", type=int, help="run one numbered section from a multi-chapter reference file")
    p.add_argument("--intro", action="store_true")
    args = p.parse_args()
    if ((args.action_pause is not None and args.action_pause < 0) or args.action_pause_before < 0
            or args.action_pause_after < 0 or args.skip_flight_after < 0 or args.pace <= 0):
        p.error("pauses must be nonnegative and pace must be positive")
    # Shell background jobs can inherit SIGINT ignored. Restore interruption
    # so the wrapper can stop input and close native capture through QUIT.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    pause_before = args.action_pause if args.action_pause is not None else args.action_pause_before
    pause_after = args.action_pause if args.action_pause is not None else args.action_pause_after
    try:
        commands = load_route(args.script, args.release, args.chapter)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    host = NativeDOS(args.control, args.out, args.milestones, args.release,
                     pause_before, pause_after, args.pace, args.skip_flight_after, args.game_ds)
    try:
        host.log(f"playing input script {args.script}; original game code unchanged; saves are not patched")
        host.log("route owns startup; waiting only on explicit route state conditions")
        host.run(args.script, commands)
    finally:
        host.close()


if __name__ == "__main__":
    main()
