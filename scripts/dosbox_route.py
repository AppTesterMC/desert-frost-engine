"""Shared validation helpers for DOSBox-X route scripts."""
from __future__ import annotations

from dataclasses import dataclass
import math

KEYS = {c.upper() for c in "1234567890qwertyuiopasdfghjklzxcvbnm"}
KEYS.update({f"F{i}" for i in range(1, 13)})
KEYS.update({"ESC", "ESCAPE", "TAB", "BACKSPACE", "RETURN", "ENTER", "SPACE",
             "LEFT", "UP", "DOWN", "RIGHT"})
OPERATORS = {"==", "!=", "<", "<=", ">", ">="}
OPS = {"==": lambda left, right: left == right, "!=": lambda left, right: left != right,
       "<": lambda left, right: left < right, "<=": lambda left, right: left <= right,
       ">": lambda left, right: left > right, ">=": lambda left, right: left >= right}
FIELDS = {"day_ticks": (2, "w", 0xFFFF), "room": (4, "w", 0xFFFF),
          "talking_to": (0x14, "w", 0xFFFF), "rallied": (0x28, "b", 0xFF),
          "charisma": (0x29, "b", 0xFF), "phase": (0x2A, "b", 0xFF),
          "location": (0x114E, "w", 0xFFFF)}


@dataclass(frozen=True)
class Command:
    number: int
    source: str
    op: str
    args: tuple[str, ...]


def integer(value: str) -> int:
    return int(value, 0)


def parse_route(text: str, release: str, source: str = "<route>") -> list[Command]:
    """Parse and validate the portable line-oriented route DSL before input."""
    if release not in ("floppy", "cd"):
        raise ValueError(f"{source}: release must be floppy or cd")
    fields = dict(FIELDS)
    fields["flight"] = (0x11C9 if release == "cd" else 0x11D6, "b", 3)
    fields["gameplay"] = (0xCE80 if release == "cd" else 0xF2C7, "b", 0xFF)
    result: list[Command] = []

    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        op = parts[0].lower()
        args = parts[1:]
        sizes = {"wait": 1, "waitgame": 1, "move": 2, "click": 3, "key": 1,
                 "checkpoint": 1, "quit": 0, "waitds": 5, "waitstate": 4,
                 "waitchange": 2, "skipflight": 1}
        if op == "type":
            message = line[len(parts[0]):].strip()
            if not message:
                raise ValueError(f"{source}:{number}: type requires text")
            for char in message:
                key = "SPACE" if char == " " else char.upper()
                if key not in KEYS:
                    raise ValueError(f"{source}:{number}: unsupported type character {char!r}")
            args = [message]
        elif op not in sizes or len(args) != sizes[op]:
            raise ValueError(f"{source}:{number}: malformed or unsupported command: {line}")

        try:
            if op in ("wait", "waitgame", "waitchange", "skipflight"):
                duration_arg = args[0] if op in ("wait", "waitgame", "skipflight") else args[1]
                duration = float(duration_arg)
                if not math.isfinite(duration) or duration < 0 or (op != "wait" and duration <= 0):
                    raise ValueError("invalid timeout/duration")
                if not duration.is_integer():
                    raise ValueError("durations must be integer milliseconds")
            elif op in ("move", "click"):
                point = args if op == "move" else args[1:]
                if op == "click" and args[0].lower() not in ("left", "middle", "right"):
                    raise ValueError("invalid mouse button")
                x, y = map(integer, point)
                if not (0 <= x <= 319 and 0 <= y <= 199):
                    raise ValueError("coordinates must fit 320x200")
            elif op == "key":
                if args[0].upper() not in KEYS:
                    raise ValueError(f"unsupported key {args[0]!r}")
            elif op == "checkpoint":
                if not args[0] or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in args[0]):
                    raise ValueError("checkpoint must use letters, digits, underscore or hyphen")
            elif op == "waitds":
                offset, width, comparison, wanted, timeout = args
                offset, wanted, timeout = integer(offset), integer(wanted), integer(timeout)
                if width not in ("b", "w") or comparison not in OPERATORS or timeout <= 0:
                    raise ValueError("invalid waitds width, comparison or timeout")
                limit = 0xFF if width == "b" else 0xFFFF
                if offset < 0 or offset + (2 if width == "w" else 1) > 0x10000 or not 0 <= wanted <= limit:
                    raise ValueError("waitds value or offset is out of range")
            elif op == "waitstate":
                field, comparison, wanted, timeout = args
                if field not in fields or comparison not in OPERATORS:
                    raise ValueError("unknown state field or comparison")
                wanted, timeout = integer(wanted), integer(timeout)
                if timeout <= 0 or not 0 <= wanted <= fields[field][2]:
                    raise ValueError("waitstate value or timeout is out of range")
            elif op == "waitchange":
                field, timeout = args
                if field not in fields or integer(timeout) <= 0:
                    raise ValueError("unknown state field or timeout")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"{source}:{number}: {exc}") from exc

        result.append(Command(number, line, op, tuple(args)))
    if not result:
        raise ValueError(f"{source}: route is empty")
    return result
