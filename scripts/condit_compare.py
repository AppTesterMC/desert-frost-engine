#!/usr/bin/env python3
"""Compare CONDIT.HSQ condition evaluations between original and engine data segments."""

import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# HSQ decompression
def unhsq(d: bytes) -> bytes:
    if len(d) < 6 or sum(d[:6]) & 0xff != 0xAB:
        return d
    src = d[6:]
    p = 0
    out = bytearray()
    q = 0
    bits = 0
    
    def bit():
        nonlocal q, bits, p
        if bits == 0:
            q = src[p] | src[p+1] << 8
            p += 2
            bits = 16
        b = q & 1
        q >>= 1
        bits -= 1
        return b
    
    while True:
        if bit():
            out.append(src[p])
            p += 1
            continue
        if bit():
            a, b = src[p], src[p+1]
            p += 2
            c = a & 7
            off = ((a >> 3) | (b << 5)) - 0x2000
            if c == 0:
                c = src[p]
                p += 1
                if c == 0:
                    break
        else:
            c = bit() * 2
            c += bit()
            off = src[p] - 256
            p += 1
        for _ in range(c + 2):
            out.append(out[len(out) + off])
    return bytes(out)


# Condition operators
OPS = {
    0x00: ('==', lambda l, r: 0xffff if l == r else 0),
    0x02: ('<',  lambda l, r: 0xffff if l < r else 0),
    0x04: ('>',  lambda l, r: 0xffff if l > r else 0),
    0x06: ('!=', lambda l, r: 0xffff if l != r else 0),
    0x08: ('<=s', lambda l, r: 0xffff if (int.from_bytes(l.to_bytes(2, 'little'), 'little', signed=True) <= 
                                               int.from_bytes(r.to_bytes(2, 'little'), 'little', signed=True)) else 0),
    0x0a: ('>=s', lambda l, r: 0xffff if (int.from_bytes(l.to_bytes(2, 'little'), 'little', signed=True) >= 
                                               int.from_bytes(r.to_bytes(2, 'little'), 'little', signed=True)) else 0),
    0x0c: ('+',  lambda l, r: (l + r) & 0xffff),
    0x0e: ('-',  lambda l, r: (l - r) & 0xffff),
    0x10: ('&',  lambda l, r: l & r),
    0x12: ('|',  lambda l, r: l | r),
}


@dataclass
class GameState:
    vars: bytearray = field(default_factory=lambda: bytearray(0x1500))
    
    def b(self, offset: int) -> int:
        return self.vars[offset] if offset < len(self.vars) else 0
    
    def w(self, offset: int) -> int:
        if offset + 1 < len(self.vars):
            return struct.unpack_from('<H', self.vars, offset)[0]
        return 0


@dataclass
class Condition:
    index: int
    offset: int
    raw_bytes: bytes
    expression: str
    
    def evaluate(self, state: GameState) -> bool:
        if self.index == 0:
            return True

        # DES-318 (same bug as DES-314 in condit_verify): raw_bytes is
        # already the per-condition slice, so evaluate from 0 -- NOT
        # self.offset (absolute table offset; indexing the slice by it
        # reads past the end and returned False for every condition).
        position = 0
        data = self.raw_bytes
        
        def operand() -> int:
            nonlocal position
            if position >= len(data):
                return 0
            kind = data[position]
            position += 1
            if kind < 0x80:
                if position >= len(data):
                    return 0
                index = data[position]
                position += 1
                return state.b(index) if kind == 1 else state.w(index)
            elif kind == 0x80:
                if position >= len(data):
                    return 0
                value = data[position]
                position += 1
                return value
            else:
                if position + 1 >= len(data):
                    return 0
                value = struct.unpack_from('<H', data, position)[0]
                position += 2
                return value
        
        left = operand()
        stack = []
        
        while position < len(data):
            op = data[position]
            position += 1
            if op == 0xff:
                break
            
            if op & 0x80:
                stack.append((left, op))
                left = operand()
            else:
                right = operand()
                op_key = op & 0x1f
                if op_key in OPS:
                    left = OPS[op_key][1](left, right)
                else:
                    left = 0
        
        if stack:
            accumulated = stack[0][0]
            for i, (stored_left, stored_op) in enumerate(stack):
                next_val = stack[i + 1][0] if i + 1 < len(stack) else left
                op_key = stored_op & 0x1f
                if op_key in OPS:
                    accumulated = OPS[op_key][1](accumulated, next_val)
                else:
                    accumulated = 0
            left = accumulated
        
        return left != 0


def parse_condit(condit_data: bytes) -> List[Condition]:
    if len(condit_data) < 2:
        return []
    
    count = struct.unpack_from('<H', condit_data, 0)[0] // 2
    conditions = []
    
    for i in range(count):
        offset = struct.unpack_from('<H', condit_data, (i + 1) * 2)[0]
        pos = offset
        while pos < len(condit_data) and condit_data[pos] != 0xff:
            pos += 1
        if pos < len(condit_data):
            pos += 1
        raw = condit_data[offset:pos]
        expr = condition_to_string(condit_data, offset)
        conditions.append(Condition(i + 1, offset, raw, expr))
    
    return conditions


def condition_to_string(data: bytes, start_offset: int) -> str:
    position = start_offset
    parts = []
    
    def operand() -> str:
        nonlocal position
        if position >= len(data):
            return '?'
        kind = data[position]
        position += 1
        if kind < 0x80:
            if position >= len(data):
                return '?'
            index = data[position]
            position += 1
            prefix = 'b' if kind == 1 else 'w'
            return f'{prefix}[{index:#x}]'
        elif kind == 0x80:
            if position >= len(data):
                return '?'
            value = data[position]
            position += 1
            return f'{value:#x}'
        else:
            if position + 1 >= len(data):
                return '?'
            value = struct.unpack_from('<H', data, position)[0]
            position += 2
            return f'{value:#x}'
    
    parts.append(operand())
    
    while position < len(data):
        op = data[position]
        position += 1
        if op == 0xff:
            break
        op_str = OPS.get(op & 0x1f, ('?%x' % op,))[0]
        if op & 0x80:
            parts.append(f'({op_str}')
        else:
            parts.append(op_str)
        parts.append(operand())
    
    return ' '.join(parts)


def load_checkpoint_ds(checkpoint_dir: Path, name: str) -> Optional[bytes]:
    """Load a data segment from a checkpoint."""
    ds_path = checkpoint_dir / f"{name}.ds.bin"
    if ds_path.exists():
        return ds_path.read_bytes()
    return None


def match_checkpoints(original_dir: Path, engine_dir: Path) -> List[Tuple[str, str, str]]:
    """Match original and engine checkpoints by name similarity."""
    original_files = {f.stem.replace('.ds', ''): f for f in original_dir.glob("*.ds.bin")}
    engine_files = {f.stem.replace('.ds', ''): f for f in engine_dir.glob("*.ds.bin")}
    
    matches = []
    
    # Direct name matches
    for name in original_files:
        if name in engine_files:
            matches.append((name, name, "exact"))
            del engine_files[name]
    
    # Fuzzy matches for common patterns
    fuzzy_map = {
        'explore-01-throne-room': 'floppy-landing',
        'explore-15-throne-room-back': 'floppy-room-scripted',
        'explore-16-leto-1': 'floppy-leto-1',
        'explore-17-leto-2': 'floppy-leto-2',
        'explore-18-leto-3': 'floppy-leto-3',
        'explore-07-map': 'floppy-map-flat',
        'explore-08-globe': 'floppy-globe',
        'explore-11-menu-save': 'floppy-menu-save',
    }
    
    for orig_name, eng_name in fuzzy_map.items():
        if orig_name in original_files and eng_name in engine_files:
            matches.append((orig_name, eng_name, "fuzzy"))
            del engine_files[eng_name]
    
    return matches


def evaluate_all_conditions(conditions: List[Condition], data_segment: bytes) -> List[bool]:
    """Evaluate all conditions against a data segment."""
    state = GameState()
    state.vars[:len(data_segment)] = data_segment
    return [cond.evaluate(state) for cond in conditions]


def compare_conditions(orig_results: List[bool], eng_results: List[bool], conditions: List[Condition]) -> Dict:
    """Compare condition evaluations between original and engine."""
    matches = 0
    mismatches = []
    for i, (orig, eng) in enumerate(zip(orig_results, eng_results)):
        if orig == eng:
            matches += 1
        else:
            mismatches.append({
                'index': i + 1,
                'expression': conditions[i].expression,
                'original': orig,
                'engine': eng,
            })
    
    return {
        'total': len(conditions),
        'matches': matches,
        'mismatches': len(mismatches),
        'mismatch_details': mismatches,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Compare CONDIT condition evaluations')
    parser.add_argument('original_dir', type=Path, help='Original game checkpoint directory')
    parser.add_argument('engine_dir', type=Path, help='Engine checkpoint directory')
    parser.add_argument('condit_dir', type=Path, help='Directory with CONDIT.HSQ')
    parser.add_argument('--output', type=Path, help='Output comparison JSON')
    parser.add_argument('--ledger', type=Path, help='Existing ledger to update')
    
    args = parser.parse_args()
    
    # Load CONDIT.HSQ
    condit_path = args.condit_dir / 'CONDIT.HSQ'
    if not condit_path.exists():
        print(f"CONDIT.HSQ not found at {condit_path}")
        return 1
    condit_raw = condit_path.read_bytes()
    condit_data = unhsq(condit_raw)
    conditions = parse_condit(condit_data)
    print(f"Loaded {len(conditions)} conditions")
    
    # Match checkpoints
    matches = match_checkpoints(args.original_dir, args.engine_dir)
    print(f"Matched {len(matches)} checkpoint pairs:")
    for orig, eng, match_type in matches:
        print(f"  {orig} <-> {eng} ({match_type})")
    
    # Load existing ledger
    ledger = {}
    if args.ledger and args.ledger.exists():
        ledger = json.loads(args.ledger.read_text())
    
    # Compare each matched pair
    all_comparisons = {}
    for orig_name, eng_name, match_type in matches:
        orig_ds = load_checkpoint_ds(args.original_dir, orig_name)
        eng_ds = load_checkpoint_ds(args.engine_dir, eng_name)
        
        if orig_ds is None or eng_ds is None:
            print(f"Warning: Missing data segment for {orig_name} / {eng_name}")
            continue
        
        orig_results = evaluate_all_conditions(conditions, orig_ds)
        eng_results = evaluate_all_conditions(conditions, eng_ds)
        comparison = compare_conditions(orig_results, eng_results, conditions)
        
        all_comparisons[f"{orig_name} <-> {eng_name}"] = {
            'original_checkpoint': orig_name,
            'engine_checkpoint': eng_name,
            'match_type': match_type,
            'comparison': comparison,
        }
        
        print(f"\n{orig_name} <-> {eng_name}:")
        print(f"  Matches: {comparison['matches']}/{comparison['total']}")
        print(f"  Mismatches: {comparison['mismatches']}")
        if comparison['mismatches'] > 0:
            for m in comparison['mismatch_details'][:5]:
                print(f"    Cond {m['index']}: orig={m['original']}, eng={m['engine']} ({m['expression'][:80]})")
            if len(comparison['mismatch_details']) > 5:
                print(f"    ... and {len(comparison['mismatch_details']) - 5} more")
        
        # Update ledger with mismatch info
        if 'conditions' not in ledger:
            ledger['conditions'] = {}
        for m in comparison['mismatch_details']:
            cond_idx = m['index']
            if cond_idx not in ledger['conditions']:
                ledger['conditions'][cond_idx] = {
                    'expression': m['expression'],
                    'mismatches': [],
                }
            ledger['conditions'][cond_idx]['mismatches'].append({
                'original_checkpoint': orig_name,
                'engine_checkpoint': eng_name,
                'original_result': m['original'],
                'engine_result': m['engine'],
            })
    
    # Save comparison results
    if args.output:
        output_data = {
            'original_dir': str(args.original_dir),
            'engine_dir': str(args.engine_dir),
            'comparisons': all_comparisons,
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output_data, indent=2))
        print(f"\nComparison saved to {args.output}")
    
    # Update ledger
    if args.ledger:
        ledger['last_comparison'] = {
            'original_dir': str(args.original_dir),
            'engine_dir': str(args.engine_dir),
            'timestamp': str(Path(__file__).stat().st_mtime),
        }
        args.ledger.parent.mkdir(parents=True, exist_ok=True)
        args.ledger.write_text(json.dumps(ledger, indent=2))
        print(f"Ledger updated at {args.ledger}")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
