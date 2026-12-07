#!/usr/bin/env python3
"""Check elapsed time between fully visible cards in a passive floppy ending.

Supply the frames directory from a normal-speed, uninterrupted ending run.
Use the original file modification times recorded by the engine's PNG writes.
Times below are milliseconds from the first fully visible card in the original
DOS executable (SHA-256 021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7).
They were measured at CS:IP 0170:1A87, on entry to the first 600-tick wait for
each card. Slide 14 writes its PNG at the end of the scroll, so its onset has
no corresponding engine checkpoint. Slide 15 checks the whole scroll interval.
"""
import argparse
from pathlib import Path


ORIGINAL_REVEALS_MS = {
    0: 0, 1: 4871, 2: 9771, 3: 14671, 4: 19586, 5: 24500, 6: 29371,
    7: 34300, 8: 39214, 9: 44171, 10: 49057, 11: 53943, 12: 58886,
    13: 63800, 15: 124642,
}
# Covers host scheduling and PNG writing. Fixed 15 ms bank refreshes drift
# over 1.2 seconds; bypassing the scroll's last 600-tick wait loses 0.6 s.
TOLERANCE_MS = 150


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    frames = parser.parse_args().frames
    anchor = frames / "ending-slide-00.png"
    try:
        start = anchor.stat().st_mtime_ns
        errors = []
        for slide, reference in ORIGINAL_REVEALS_MS.items():
            stamp = (frames / f"ending-slide-{slide:02d}.png").stat().st_mtime_ns
            observed = (stamp - start) / 1_000_000
            error = observed - reference
            if abs(error) > TOLERANCE_MS:
                errors.append(f"Slide {slide}: {error:+.0f} ms from the original reveal")
    except OSError as exc:
        parser.exit(1, f"Could not read the ending capture: {exc}\n")
    for line in errors:
        print(line)
    count = len(ORIGINAL_REVEALS_MS) - 1
    print(f"{count - len(errors)}/{count} timed reveals within {TOLERANCE_MS} ms of the DOS original")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
