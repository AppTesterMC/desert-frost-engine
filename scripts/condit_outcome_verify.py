#!/usr/bin/env python3
# DES-284 guard: despite the historical name, this script does NOT verify
# gameplay outcomes. find_applicable_entries() simulates which dialogue
# entries a predicate evaluation would make applicable on a checkpoint
# state; no paired original/engine branch take, selected dialogue/action
# commit, or persistent-state change is observed here. Its 'matches' are
# therefore predicate/constructed-applicable-entry matches ONLY and must
# never be counted as gameplay-outcome 'verified' (see --paired-evidence
# gates in verify_conditions_per_checkpoint.py / condit_update_ledger.py).
"""Compare predicate-applicable dialogue entries per checkpoint (NOT gameplay verification)."""

import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Any, Optional

# HSQ decompression (from dune_dat.py - correct implementation)
def unhsq(data: bytes) -> bytes:
    if len(data) < 6 or (sum(data[:6]) & 0xff) != 0xAB:
        return data
    packed = data[3] | (data[4] << 8)
    if packed != len(data):
        return data
    size = data[0] | (data[1] << 8) | (data[2] << 16)
    out = bytearray()
    pos = 6
    queue = 0

    def rd16():
        nonlocal pos
        v = data[pos] | (data[pos + 1] << 8); pos += 2; return v

    def rd8():
        nonlocal pos
        v = data[pos]; pos += 1; return v

    def bit():
        nonlocal queue
        q = queue
        b = q & 1
        q >>= 1
        if q == 0:
            q = rd16()
            b = q & 1
            q = 0x8000 | (q >> 1)
        queue = q
        return b

    while True:
        if bit():
            out.append(rd8())
        else:
            if bit():
                word = rd16()
                count = word & 7
                offset = 8192 - (word >> 3)
                if count == 0:
                    count = rd8()
                if count == 0:
                    break
            else:
                b0 = bit(); b1 = bit()
                count = 2 * b0 + b1
                offset = 256 - rd8()
            for _ in range(count + 2):
                out.append(out[len(out) - offset])
    return bytes(out[:size]) if size else bytes(out)


# Condition operators
OPS = {
    0x00: ('==', lambda l, r: 0xffff if l == r else 0),
    0x02: ('<',  lambda l, r: 0xffff if l < r else 0),
    0x04: ('>',  lambda l, r: 0xffff if l > r else 0),
    0x06: ('!=', lambda l, r: 0xffff if l != r else 0),
    0x08: ('<=s', lambda l, r: 0xffff if (
        int.from_bytes(l.to_bytes(2, 'little'), 'little', signed=True) <= 
        int.from_bytes(r.to_bytes(2, 'little'), 'little', signed=True)) else 0),
    0x0a: ('>=s', lambda l, r: 0xffff if (
        int.from_bytes(l.to_bytes(2, 'little'), 'little', signed=True) >= 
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


def load_dialogue_entries(dialogue_data: bytes, release: str = 'floppy') -> List[Dict]:
    split_index = 0x70 if release in ('floppy', 'amiga') else 0x60
    split = struct.unpack_from('<H', dialogue_data, split_index)[0]
    
    entries = []
    num_lists = struct.unpack_from('<H', dialogue_data, 0)[0] // 2
    
    for list_idx in range(num_lists):
        offset = struct.unpack_from('<H', dialogue_data, list_idx * 2)[0]
        if offset == 0xffff or offset + 4 > len(dialogue_data):
            continue
        
        pos = offset
        while pos + 4 <= len(dialogue_data):
            b0, b1, b2, b3 = dialogue_data[pos:pos+4]
            if b0 == 0xff and b1 == 0xff:
                break
            
            condition = ((b2 >> 6) << 8) | b1
            sentence = ((b2 & 3) << 8) | b3
            action = b0 & 0x0f
            said = bool(b0 & 0x80)
            repeatable = bool(b0 & 0x40)
            group_mask = (b0 >> 4) & 0x03
            flags2 = b2
            topic = (flags2 >> 2) & 0x0f
            second_phrase = pos >= split
            
            character = list_idx // 8
            list_num = list_idx % 8
            
            entries.append({
                'offset': pos,
                'character': character,
                'list': list_num,
                'condition': condition,
                'sentence': sentence - 1 if sentence else 0,
                'action': action,
                'said': said,
                'repeatable': repeatable,
                'group_mask': group_mask,
                'topic': topic,
                'second_phrase': second_phrase,
                'flags': b0,
                'flags2': b2,
            })
            pos += 4
    
    return entries


def find_applicable_entries(entries: List[Dict], state: GameState, 
                            conditions: List[Condition],
                            character: int, list_num: int, 
                            mask: int = 0x80) -> List[Dict]:
    applicable = []
    for entry in entries:
        if entry['character'] != character or entry['list'] != list_num:
            continue
        skip = entry['said'] and not entry['repeatable'] and (entry['flags'] & mask) != 0
        if skip:
            continue
        cond_idx = entry['condition']
        if cond_idx == 0 or (cond_idx <= len(conditions) and conditions[cond_idx - 1].evaluate(state)):
            applicable.append(entry)
    return applicable


def load_checkpoint_ds(checkpoint_dir: Path, name: str) -> Optional[bytes]:
    ds_path = checkpoint_dir / f"{name}.ds.bin"
    if ds_path.exists():
        return ds_path.read_bytes()
    return None


def compare_gameplay_outcomes(orig_dir: Path, eng_dir: Path, condit_data: bytes, dialogue_data: bytes,
                              checkpoint_name: str, release: str = 'floppy') -> Dict:
    """Compare gameplay outcomes for a single checkpoint."""
    orig_ds = load_checkpoint_ds(orig_dir, checkpoint_name)
    eng_ds = load_checkpoint_ds(eng_dir, checkpoint_name)
    
    if orig_ds is None or eng_ds is None:
        return {'error': f'Missing data segment for {checkpoint_name}',
                'classification': 'predicate_only_constructed_applicable_entries',
                'gameplay_outcome_verified': False, 'verified_count': 0}
    
    conditions = parse_condit(condit_data)
    entries = load_dialogue_entries(dialogue_data, release)
    
    orig_state = GameState()
    orig_state.vars[:len(orig_ds)] = orig_ds
    
    eng_state = GameState()
    eng_state.vars[:len(eng_ds)] = eng_ds
    
    # Get all unique character/list pairs that have entries
    char_list_pairs = set((e['character'], e['list']) for e in entries)
    
    mismatches = []
    matches = 0
    total_pairs = 0
    
    for char, lst in char_list_pairs:
        orig_applicable = find_applicable_entries(entries, orig_state, conditions, char, lst)
        eng_applicable = find_applicable_entries(entries, eng_state, conditions, char, lst)
        
        total_pairs += 1
        
        # Compare applicable entries
        orig_sig = [(e['condition'], e['sentence'], e['action'], e['said'], e['repeatable'], e['group_mask'], e['topic']) for e in orig_applicable]
        eng_sig = [(e['condition'], e['sentence'], e['action'], e['said'], e['repeatable'], e['group_mask'], e['topic']) for e in eng_applicable]
        
        if orig_sig == eng_sig:
            matches += 1
        else:
            mismatches.append({
                'character': char,
                'list': lst,
                'original_entries': orig_applicable,
                'engine_entries': eng_applicable,
            })
    
    return {
        'checkpoint': checkpoint_name,
        'total_character_list_pairs': total_pairs,
        # 'matches' = predicate-applicable entries agree on both states.
        # NOT gameplay verification (DES-284): no paired branch commit,
        # selected dialogue/action commit, or persistent-state parity.
        'classification': 'predicate_only_constructed_applicable_entries',
        'gameplay_outcome_verified': False,
        'verified_count': 0,
        'matches': matches,
        'mismatches': len(mismatches),
        'mismatch_details': mismatches,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Compare gameplay outcomes between original and engine')
    parser.add_argument('original_dir', type=Path, help='Original game checkpoint directory')
    parser.add_argument('engine_dir', type=Path, help='Engine checkpoint directory')
    parser.add_argument('condit_path', type=Path, help='CONDIT.HSQ path')
    parser.add_argument('dialogue_path', type=Path, help='DIALOGUE.HSQ path')
    parser.add_argument('--release', default='floppy', help='Game edition')
    parser.add_argument('--output', type=Path, help='Output JSON')
    parser.add_argument('--checkpoints', nargs='+', help='Specific checkpoints to compare')
    
    args = parser.parse_args()
    
    condit_data = unhsq(args.condit_path.read_bytes())
    dialogue_data = unhsq(args.dialogue_path.read_bytes())
    
    # Find checkpoints
    if args.checkpoints:
        checkpoints = args.checkpoints
    else:
        checkpoints = sorted({f.stem.replace('.ds', '') for f in args.original_dir.glob("*.ds.bin") 
                              if f.stem.replace('.ds', '') in {f2.stem.replace('.ds', '') for f2 in args.engine_dir.glob("*.ds.bin")}})
    
    print(f"Comparing {len(checkpoints)} checkpoints...")
    
    all_results = {}
    total_mismatches = 0
    
    for cp in checkpoints:
        result = compare_gameplay_outcomes(args.original_dir, args.engine_dir, condit_data, dialogue_data, cp, args.release)
        all_results[cp] = result
        if result.get('mismatches', 0) > 0:
            total_mismatches += result['mismatches']
            print(f"  {cp}: {result['matches']}/{result['total_character_list_pairs']} pairs match, {result['mismatches']} mismatches")
            for m in result['mismatch_details']:
                print(f"    Char {m['character']}, List {m['list']}:")
                print(f"      Original: {len(m['original_entries'])} entries")
                for e in m['original_entries']:
                    print(f"        Cond={e['condition']}, Sent={e['sentence']}, Act={e['action']}, Said={e['said']}, Rep={e['repeatable']}, Mask={e['group_mask']}, Topic={e['topic']}")
                print(f"      Engine: {len(m['engine_entries'])} entries")
                for e in m['engine_entries']:
                    print(f"        Cond={e['condition']}, Sent={e['sentence']}, Act={e['action']}, Said={e['said']}, Rep={e['repeatable']}, Mask={e['group_mask']}, Topic={e['topic']}")
        else:
            print(f"  {cp}: OK ({result['matches']}/{result['total_character_list_pairs']} pairs)")
    
    # DES-284: loud labelling so no consumer can read these matches as
    # gameplay verification. Verified stays 0 without paired evidence.
    print("WARNING (DES-284): results are predicate/constructed-applicable-entry "
          "matches only, NOT gameplay verification; gameplay verified count = 0.",
          file=sys.stderr)
    if args.output:
        output_data = {
            'original_dir': str(args.original_dir),
            'engine_dir': str(args.engine_dir),
            'release': args.release,
            'classification': 'predicate_only_constructed_applicable_entries',
            'gameplay_outcome_verified': False,
            'results': all_results,
            'summary': {
                'total_checkpoints': len(checkpoints),
                'total_mismatches': total_mismatches,
                'classification': 'predicate_only_constructed_applicable_entries',
                'gameplay_verified_count': 0,
                'verified_count': 0,
            }
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output_data, indent=2))
        print(f"\nResults saved to {args.output}")
    
    print(f"\nSummary: {len(checkpoints)} checkpoints, {total_mismatches} total mismatches")
    return 0 if total_mismatches == 0 else 1


if __name__ == '__main__':
    import sys
    sys.exit(main())
