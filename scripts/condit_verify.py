#!/usr/bin/env python3
"""CONDIT.HSQ condition verification tool.

Parses CONDIT.HSQ expressions, evaluates them against game states,
and compares original vs engine outcomes for fidelity verification.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# HSQ decompression (from dune_sprite_sheet.py)
def unhsq(d: bytes) -> bytes:
    """Decompress HSQ data."""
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


# RLE decompression for save files
kRleMarker = 0xf7

def decode_rle(packed: bytes) -> bytes:
    """Decode RLE compressed data."""
    body = bytearray()
    i = 0
    while i < len(packed):
        b = packed[i]
        i += 1
        count = 1
        value = b
        if b == kRleMarker:
            if i + 1 >= len(packed):
                break
            count = packed[i]
            value = packed[i + 1]
            i += 2
            if count == 0:
                break
        body.extend([value] * count)
    return bytes(body)


# Save format constants from saves.h
kMapFlagBytes = 0x317f      # 12671 bytes
kExtraSize = 0xa2           # 162 bytes
kDialogueSlack = 36         # floppy
kDialogueSlackCd = 0x68     # CD
kSavedSizeFloppy = 4718     # floppy data segment size
kSavedSizeCd = 4705         # CD data segment size


def parse_save(save_path: Path, is_floppy: bool = True) -> Optional[bytes]:
    """Parse a Dune save file and return the data segment (game state)."""
    data = save_path.read_bytes()
    
    if len(data) < 6:
        return None
    
    marker_low = data[2]
    file_len = struct.unpack_from('<H', data, 4)[0]
    
    if marker_low != kRleMarker:
        print(f"Warning: unexpected RLE marker {marker_low:#x}")
    
    if file_len != len(data) - 2:
        print(f"Warning: file length mismatch: header={file_len}, actual={len(data) - 2}")
    
    rle_data = data[6:]
    body = decode_rle(rle_data)
    
    dialogue_start = kMapFlagBytes + kExtraSize
    slack = kDialogueSlack if is_floppy else kDialogueSlackCd
    saved_size = kSavedSizeFloppy if is_floppy else kSavedSizeCd
    
    dialogue_size = len(body) - dialogue_start - slack - saved_size
    
    if dialogue_size < 0:
        return None
    
    data_segment_start = dialogue_start + dialogue_size + slack
    data_segment = body[data_segment_start:data_segment_start + saved_size]
    
    return data_segment


# Condition operators from dialogue.cpp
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

# GameState variable offsets from dialogue.h
class GameStateOffsets:
    kRandomBits = 0x00
    kGameTime = 0x02
    kLocationAndRoom = 0x04
    kPersonsMet = 0x0e
    kPersonsWith = 0x10
    kPersonsInRoom = 0x12
    kPersonsTalkingTo = 0x14
    kSietchesAvailable = 0x27
    kFremenTroops = 0x28
    kCharisma = 0x29
    kPhase = 0x2a
    kDaysToShipment = 0xcf
    kHeadIndex = 0xe8
    kCurrentLocation = 0x114e
    kNameTable = 0x11eb


@dataclass
class GameState:
    """Game state matching the original executable's data segment."""
    vars: bytearray = field(default_factory=lambda: bytearray(0x1500))
    
    def b(self, offset: int) -> int:
        return self.vars[offset] if offset < len(self.vars) else 0
    
    def w(self, offset: int) -> int:
        if offset + 1 < len(self.vars):
            return struct.unpack_from('<H', self.vars, offset)[0]
        return 0
    
    def set_b(self, offset: int, value: int):
        if offset < len(self.vars):
            self.vars[offset] = value & 0xff
    
    def set_w(self, offset: int, value: int):
        if offset + 1 < len(self.vars):
            struct.pack_into('<H', self.vars, offset, value & 0xffff)
    
    @classmethod
    def new_game(cls) -> 'GameState':
        """Return a minimal synthetic state, not a captured post-intro game."""
        gs = cls()
        gs.vars[0xfc] = 1  # Byte 0xFC: always-true conditions
        gs.set_w(GameStateOffsets.kPersonsInRoom, 1)
        return gs
    
    @classmethod
    def from_data_segment(cls, data_segment: bytes) -> 'GameState':
        """Create GameState from a raw data segment."""
        gs = cls()
        gs.vars[:len(data_segment)] = data_segment
        return gs
    
    @classmethod
    def from_save(cls, save_path: Path, is_floppy: bool = True) -> 'GameState':
        """Load game state from a DUNE*.SAV file."""
        data_segment = parse_save(save_path, is_floppy)
        if data_segment is None:
            raise ValueError(f"Failed to parse save file: {save_path}")
        return cls.from_data_segment(data_segment)


@dataclass
class Condition:
    """A single CONDIT.HSQ condition expression."""
    index: int  # 1-based
    offset: int  # offset into condition data
    raw_bytes: bytes
    expression: str  # human-readable expression
    
    def evaluate(self, state: GameState) -> bool:
        """Evaluate this condition against a game state.

        Index convention (DES-314): ``self.index`` is the 1-based
        CONDIT.HSQ table position used by DIALOGUE entries.
        ``raw_bytes`` is already the slice for this condition, so
        evaluation starts at position 0 -- NOT at ``self.offset``
        (the absolute table offset; indexing the slice by it reads
        past the end and returned False for every condition).
        A parsed condition's index is the original one-based directory ID,
        so it corresponds directly to the native oracle's same index.
        """
        if self.index == 0:
            return True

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
        
        # Get first operand
        left = operand()
        
        # Stack for deferred operations (operators with bit 7 set)
        stack = []
        
        while position < len(data):
            op = data[position]
            position += 1
            if op == 0xff:
                break
            
            if op & 0x80:
                # Deferred operation - push to stack
                stack.append((left, op))
                left = operand()
            else:
                # Immediate operation
                right = operand()
                op_key = op & 0x1f
                if op_key in OPS:
                    left = OPS[op_key][1](left, right)
                else:
                    left = 0
        
        # Resolve stacked operations from oldest (first in stack)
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
    
    def __str__(self) -> str:
        return f"Condition {self.index}: {self.expression}"


def parse_condit(condit_data: bytes) -> List[Condition]:
    """Parse CONDIT.HSQ data into a list of Condition objects."""
    if len(condit_data) < 2:
        raise ValueError('missing or truncated condition directory')
    
    directory_size = struct.unpack_from('<H', condit_data, 0)[0]
    if not directory_size or directory_size % 2 or directory_size > len(condit_data):
        raise ValueError('invalid condition directory size')
    count = directory_size // 2
    conditions = []
    
    for i in range(count):
        # The first word is itself the first expression offset and the size
        # of the directory; condition IDs are one-based, entries zero-based.
        offset = struct.unpack_from('<H', condit_data, i * 2)[0]
        if offset < directory_size or offset >= len(condit_data):
            raise ValueError(f'invalid offset for condition {i + 1}')
        pos = offset
        while True:
            if pos >= len(condit_data):
                raise ValueError(f'truncated operand for condition {i + 1}')
            # Only an operator byte is a terminator. Operand bytes may also
            # contain 0xff, including a byte immediate or a word component.
            pos += 2 if condit_data[pos] <= 0x80 else 3
            if pos >= len(condit_data):
                raise ValueError(f'missing terminator for condition {i + 1}')
            op = condit_data[pos]
            pos += 1
            if op == 0xff:
                break
        raw = condit_data[offset:pos]
        expr = condition_to_string(condit_data, offset)
        conditions.append(Condition(i + 1, offset, raw, expr))
    
    return conditions


def condition_to_string(data: bytes, start_offset: int) -> str:
    """Convert a condition expression to human-readable string."""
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
    """Parse DIALOGUE.HSQ entries with their conditions."""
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
    """Find dialogue entries that match the current state for a character/list."""
    applicable = []
    for entry in entries:
        if entry['character'] != character or entry['list'] != list_num:
            continue
        # Check skip logic: said and not repeatable and in mask
        skip = entry['said'] and not entry['repeatable'] and (entry['flags'] & mask) != 0
        if skip:
            continue
        # Evaluate condition
        cond_idx = entry['condition']
        if cond_idx == 0 or (cond_idx <= len(conditions) and conditions[cond_idx - 1].evaluate(state)):
            applicable.append(entry)
    return applicable


@dataclass
class ConditionVerification:
    """Verification result for a single condition in a specific game state."""
    condition_index: int
    expression: str
    game_state_id: str
    result: bool
    verified: bool = False  # Set to True after comparing with original/engine
    mismatch: bool = False
    notes: str = ""


@dataclass
class EditionLedger:
    """Per-edition condition verification ledger."""
    edition: str
    total_conditions: int
    conditions: Dict[int, Dict] = field(default_factory=dict)  # condition_index -> verification data
    game_states: Dict[str, Dict] = field(default_factory=dict)  # state_id -> state info
    verified_count: int = 0
    mismatch_count: int = 0
    unverified_count: int = 0
    partial_count: int = 0
    
    def to_dict(self) -> Dict:
        return {
            'conditionParserVersion': 2,
            'edition': self.edition,
            'total_conditions': self.total_conditions,
            'verified_count': self.verified_count,
            'mismatch_count': self.mismatch_count,
            'unverified_count': self.unverified_count,
            'partial_count': self.partial_count,
            'conditions': self.conditions,
            'game_states': self.game_states,
        }


def build_ledger_for_edition(edition_dir: Path, edition: str, save_files: List[Path]) -> EditionLedger:
    """Build a verification ledger for a specific edition."""
    # Load CONDIT.HSQ
    condit_path = edition_dir / 'CONDIT.HSQ'
    if not condit_path.exists():
        raise FileNotFoundError(f"CONDIT.HSQ not found at {condit_path}")
    condit_raw = condit_path.read_bytes()
    condit_data = unhsq(condit_raw)
    
    # Load DIALOGUE.HSQ
    dialogue_path = edition_dir / 'DIALOGUE.HSQ'
    if not dialogue_path.exists():
        raise FileNotFoundError(f"DIALOGUE.HSQ not found at {dialogue_path}")
    dialogue_raw = dialogue_path.read_bytes()
    dialogue_data = unhsq(dialogue_raw)
    
    # Parse conditions
    conditions = parse_condit(condit_data)
    
    # Parse dialogue entries
    entries = load_dialogue_entries(dialogue_data, edition)
    
    # Create ledger
    ledger = EditionLedger(
        edition=edition,
        total_conditions=len(conditions),
    )
    
    # This is a minimal constructed state, not a captured post-intro save.
    initial_state = GameState.new_game()
    ledger.game_states['initial'] = {
        'source': 'synthetic',
        'description': 'Minimal constructed state; not a captured playable game',
    }
    
    # Add save game states
    for i, save_file in enumerate(save_files):
        try:
            state = GameState.from_save(save_file, is_floppy=(edition in ('floppy', 'amiga')))
            state_id = f'save_{save_file.stem}'
            ledger.game_states[state_id] = {
                'source': str(save_file),
                'description': f'Save game {save_file.name}',
            }
        except Exception as e:
            print(f"Warning: Failed to load save {save_file}: {e}")
    
    # Evaluate all conditions against all game states
    for cond in conditions:
        cond_data = {
            'index': cond.index,
            'expression': cond.expression,
            'offset': cond.offset,
            'evaluations': {},
            'status': 'unverified',
        }
        
        for state_id, state_info in ledger.game_states.items():
            if state_id == 'initial':
                state = initial_state
            else:
                save_path = Path(state_info['source'])
                state = GameState.from_save(save_path, is_floppy=(edition in ('floppy', 'amiga')))
            
            result = cond.evaluate(state)
            cond_data['evaluations'][state_id] = {
                'result': result,
                'verified': False,
                'mismatch': False,
            }
        
        ledger.conditions[cond.index] = cond_data
        ledger.unverified_count += 1
    
    return ledger


def save_ledger(ledger: EditionLedger, output_path: Path):
    """Save verification ledger to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(ledger.to_dict(), indent=2))


def load_ledger(ledger_path: Path) -> Optional[EditionLedger]:
    """Load verification ledger from JSON."""
    if not ledger_path.exists():
        return None
    data = json.loads(ledger_path.read_text())
    if data.get('conditionParserVersion') != 2:
        raise ValueError(
            'Legacy ledger may contain results from the incorrect condition parser; '
            'retain it for inspection and regenerate a separate ledger')
    ledger = EditionLedger(
        edition=data['edition'],
        total_conditions=data['total_conditions'],
        conditions=data.get('conditions', {}),
        game_states=data.get('game_states', {}),
        verified_count=data.get('verified_count', 0),
        mismatch_count=data.get('mismatch_count', 0),
        unverified_count=data.get('unverified_count', 0),
        partial_count=data.get('partial_count', 0),
    )
    return ledger


def print_ledger_summary(ledger: EditionLedger):
    """Print a summary of the ledger."""
    print(f"\n=== {ledger.edition.upper()} Edition Ledger ===")
    print(f"Total conditions: {ledger.total_conditions}")
    print(f"Verified: {ledger.verified_count}")
    print(f"Mismatches: {ledger.mismatch_count}")
    print(f"Partial: {ledger.partial_count}")
    print(f"Unverified: {ledger.unverified_count}")
    print(f"Game states: {len(ledger.game_states)}")
    for state_id, info in ledger.game_states.items():
        print(f"  {state_id}: {info['description']}")


def main():
    parser = argparse.ArgumentParser(description='CONDIT.HSQ fidelity verification')
    parser.add_argument('edition_dir', type=Path, help='Path to edition data directory')
    parser.add_argument('--edition', default='floppy', choices=['floppy', 'cd', 'amiga', 'segacd', 'megacd', 'demo'],
                        help='Game edition')
    parser.add_argument('--output', type=Path,
                        help='New output path, or the explicitly loaded version-2 ledger')
    parser.add_argument('--ledger', type=Path, help='Existing parser-version-2 ledger to display (not re-evaluated)')
    parser.add_argument('--saves', nargs='+', type=Path, help='Save files to include')
    parser.add_argument('--dump-conditions', action='store_true', 
                        help='Dump all conditions to stdout')
    parser.add_argument('--summary', action='store_true', help='Print ledger summary')
    
    args = parser.parse_args()

    if args.output and args.output.exists() and args.output != args.ledger:
        parser.error('Output already exists; choose a new path to preserve the existing ledger')
    
    # Find save files if not specified
    save_files = args.saves or []
    if not save_files:
        for pattern in ['DUNE*.SAV', 'DUNE*M*.SAV']:
            save_files.extend(sorted(args.edition_dir.glob(pattern)))
    
    print(f"Using save files: {[str(s) for s in save_files]}")
    
    # Load existing ledger if provided
    ledger = None
    if args.ledger and args.ledger.exists():
        try:
            ledger = load_ledger(args.ledger)
        except ValueError as exc:
            parser.error(str(exc))
        print(f"Loaded existing ledger from {args.ledger}")
        print('Warning: loaded ledger results were not re-evaluated.', file=sys.stderr)
    
    # Build or update ledger
    if ledger is None:
        ledger = build_ledger_for_edition(args.edition_dir, args.edition, save_files)
    
    # Save ledger
    if args.output:
        save_ledger(ledger, args.output)
        print(f"Saved ledger to {args.output}")
    
    # Print summary
    if args.summary or not args.output:
        print_ledger_summary(ledger)
    
    # Dump conditions if requested
    if args.dump_conditions:
        condit_raw = (args.edition_dir / 'CONDIT.HSQ').read_bytes()
        condit_data = unhsq(condit_raw)
        conditions = parse_condit(condit_data)
        for cond in conditions:
            print(cond)


if __name__ == '__main__':
    main()
