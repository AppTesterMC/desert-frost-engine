#!/usr/bin/env python3
"""Check the staged shipment-world probe's bounded debit and CD control."""
import argparse
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--floppy-output', type=Path, required=True)
ap.add_argument('--floppy-log', type=Path, required=True)
ap.add_argument('--cd-baseline', type=Path, required=True)
ap.add_argument('--cd-output', type=Path, required=True)
args = ap.parse_args()


def rows(path):
    return [[int(value) for value in line.split()] for line in path.read_text().splitlines()]


expected = [[0, 54, 0, 7, 1], [20, 54, 0, 27, 5],
            [54, 54, 0, 61, 15], [125, 54, 71, 61, 15]]
actual = rows(args.floppy_output)
if actual != expected:
    raise SystemExit(f'FAIL: floppy shipment guard: {actual} != {expected}')
guards = [line for line in args.floppy_log.read_text().splitlines() if line.startswith('Shipments: agreed amount ')]
if guards != [f'Shipments: agreed amount 54 exceeds stock {stock}; limited to available stock' for stock in (0, 20)]:
    raise SystemExit(f'FAIL: expected two low-stock guard messages, got {guards}')
before, after = rows(args.cd_baseline), rows(args.cd_output)
if len(before) != 4 or before != after or any(len(row) != 5 for row in after):
    raise SystemExit('FAIL: synthetic CD engine control changed or is incomplete')
print('PASS: insufficient stock is bounded; exact and excess stock retain expected debit')
print('PASS: synthetic CD engine output unchanged')
print('LIMITS: injected state and fixture; no natural original-game or native CD comparison')
