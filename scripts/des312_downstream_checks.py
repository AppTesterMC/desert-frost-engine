#!/usr/bin/env python3
"""DES-312: multi-state downstream check for b19 and rand_bits (DS:00-01).

Evidence only. No ledger upgrades, no engine changes.

Three layers, all on retained artifacts (no new original gameplay run):
  A. Static scan inventory: every floppy CONDIT that reads b[0x19] (35) or
     w[0x00] (21), with its DIALOGUE entries (character/list/position) and
     the scan entry points that can evaluate each list at origin/main
     82ec203 (dialogue.cpp Conversation::start clear rule: oneList=False
     normal talk clears ds:19; oneList=True verb/contact/phase/entry/
     leave/scene scans do not).
  B. Predicate sensitivity per retained DS snapshot: flip b19 0<->255 and
     sweep the rand_bits low byte 0..255 (every rand_bits condition masks
     the word with a value < 0x100, so the high byte cannot matter).
     Cross-checked against the original 8086 condition routine through
     the unicorn oracle when that external inventory is present.
  C. Said-agnostic first-match scan simulation per snapshot: for each
     scan, the selected entry under the snapshot bytes vs the toggled
     byte/word. This is a heuristic, not a reachability bound: the live
     DIALOGUE said flags are not in the DS snapshots, and ignoring skips
     can produce either false positives or false negatives.

Usage: python3 scripts/des312_downstream_checks.py --out PATH.json [--summary-only]
Snapshots and the oracle are external retained fixtures; paths and the
oracle-index mapping are recorded in the output JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from condit_verify import OPS, load_dialogue_entries, parse_condit, unhsq  # noqa: E402

HOME = Path.home()
CRYO = HOME / 'Cryogenic-local'
SNAPSHOTS = {
    'newgame-throne': CRYO / '.local/des290-ds19-focused-baseline-20261228/native/frames/00-prelude-throne-room.ds.bin',
    'post-protest-saved': CRYO / '.local/des290-ds19-focused-baseline-20261228/native/frames/saved.ds.bin',
    'protest-shown-leave-one': CRYO / '.local/des290-ds19-focused-baseline-20261228/native/frames/leave-one.ds.bin',
    'contact-restored-map': CRYO / '.local/des290-contact-after-roundtrip-20261228/native/frames/restored-map.ds.bin',
    'contact-one': CRYO / '.local/des290-contact-after-roundtrip-20261228/native/frames/contact-one.ds.bin',
    'ship-talk1': CRYO / '.local/des284-ship-double-arx716bt/native-save/capture/talk1.ds.bin',
    'chani-room': HOME / 'Dune-DOS-reference/captures/chani/rescue/ch-4-room.ds.bin',
    'chani-follow': HOME / 'Dune-DOS-reference/captures/chani/rescue/ch-3-follow.ds.bin',
}
OBSERVER_LOGS = {
    'duncan-stop-native': CRYO / '.local/des290-ds19-focused-baseline-20261228/native/frames/autoplay.log',
    'duncan-next-native': CRYO / '.local/des290-ds19-next-probe-20261228/native/frames/autoplay.log',
    'contact-native': CRYO / '.local/des290-contact-after-roundtrip-20261228/native/frames/autoplay.log',
}
ORACLE_DIR = CRYO / 'notes/temp/des33-condition-parity/inventory'
CODE_SEGMENT = CRYO / 'notes/temp/des253-credit-clock-dec07/floppy-code-segment.bin'
NAMES = {0: 'Leto', 1: 'Jessica', 2: 'Thufir', 3: 'Duncan', 4: 'Gurney', 5: 'Stilgar',
         6: 'Liet', 7: 'Chani', 8: 'Harah', 9: 'Baron', 10: 'Feyd', 11: 'Emperor',
         12: 'prisoner', 13: 'smuggler', 14: 'Fremen', 15: 'chief', 16: 'system'}

# Scan entry points at 82ec203 (scene.cpp / story_scene.cpp / dialogue.cpp).
# normal: Conversation::start(char) oneList=False -> clears ds:19, lists 0..3.
# skip scans start with oneList=True -> ds:19 keeps its leftover value.
SCANS = [
    # name, kind, character or 'present', list(s), mask
    ('normal-talk', 'clear', 'each', (0, 1, 2, 3), 0x80),
    ('verb-come/work', 'skip', 'each', (5,), 0x20),
    ('verb-stay', 'skip', 'each', (6,), 0x20),
    ('contact-chief', 'skip', (15,), (2,), 0x80),
    ('troop-reaction-chief', 'skip', (15,), (4,), 0x20),
    ('room-entry', 'skip', 'present', (4,), 0x80),
    ('room-leave', 'skip', 'present', (4,), 0x80),
    ('phase-trigger', 'skip', (16,), (7,), 0x80),
    ('scene-lines', 'skip', 'each', (7,), 0x80),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def display_path(path: Path) -> str:
    try:
        return '~/' + str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def load_state(path: Path) -> bytearray:
    data = path.read_bytes()
    assert len(data) == 65536, (path, len(data))
    return bytearray(data[:0x1500])


def stage_speaker(vars_: bytearray, character: int) -> None:
    """Conversation::stageSpeakerForConditions (dialogue.cpp): ds:18/ds:16."""
    if character < 16:
        record = 0xfd8 + 16 * character
        flags = vars_[record + 15]
        vars_[0x18] = flags
        stamp = struct.unpack_from('<H', vars_, record + ((flags & 0x40) and 8 or 0x0a))[0]
        struct.pack_into('<H', vars_, 0x16, (struct.unpack_from('<H', vars_, 2)[0] - stamp) & 0xffff)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True, help='explicit output path; detailed output can contain game data')
    ap.add_argument('--no-native', action='store_true', help='skip unicorn oracle cross-check')
    ap.add_argument('--summary-only', action='store_true', help='write aggregate counts and hashes without extracted expressions or dialogue records')
    args = ap.parse_args()

    floppy = ROOT / 'data/floppy'
    condit_data = unhsq((floppy / 'CONDIT.HSQ').read_bytes())
    conds = parse_condit(condit_data)
    by_index = {c.index: c for c in conds}
    entries = load_dialogue_entries(unhsq((floppy / 'DIALOGUE.HSQ').read_bytes()), 'floppy')
    entries_by_list: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for e in entries:
        entries_by_list[(e['character'], e['list'])].append(e)
    for lst in entries_by_list.values():
        lst.sort(key=lambda e: e['offset'])

    b19_ids = [c.index for c in conds if '[0x19]' in c.expression]
    rng_ids = [c.index for c in conds if 'w[0x0]' in c.expression.replace('w[0x0]', 'w[0x0]')]
    # w[0x0] substring also matches nothing else; keep the explicit list check:
    rng_ids = [i for i in rng_ids if 'w[0x0]' in by_index[i].expression]
    assert len(b19_ids) == 35, b19_ids
    assert len(rng_ids) == 21, rng_ids

    def entry_desc(e: dict) -> dict:
        pos = entries_by_list[(e['character'], e['list'])].index(e)
        return {'character': e['character'], 'name': NAMES.get(e['character'], '?'),
                'list': e['list'], 'positionInList': pos, 'sentenceZeroBased': e['sentence'],
                'action': e['action'], 'repeatable': e['repeatable']}

    inventory = {}
    for cid in sorted(set(b19_ids) | set(rng_ids)):
        inventory[str(cid)] = {
            'expression': by_index[cid].expression,
            'readsB19': cid in b19_ids, 'readsRandBitsWord': cid in rng_ids,
            'entries': [entry_desc(e) for e in entries if e['condition'] == cid],
        }
    structural = {
        'b19ConditionsInList4': sum(1 for e in entries if e['list'] == 4 and e['condition'] in b19_ids),
        'b19ConditionsInList7': sum(1 for e in entries if e['list'] == 7 and e['condition'] in b19_ids),
        'b19VerbListEntries': [entry_desc(e) for e in entries if e['list'] in (5, 6) and e['condition'] in b19_ids],
        'phaseTriggerList16_7Conditions': sorted({e['condition'] for e in entries if e['character'] == 16 and e['list'] == 7}),
        'listsThatReadB19': sorted({e['list'] for e in entries if e['condition'] in b19_ids}),
        'listsThatReadRandBits': sorted({e['list'] for e in entries if e['condition'] in rng_ids}),
    }

    states: dict[str, bytearray] = {}
    state_info = {}
    for name, path in SNAPSHOTS.items():
        if not path.exists():
            print(f'MISSING snapshot {name}: {path}', file=sys.stderr)
            continue
        raw = path.read_bytes()
        vars_ = load_state(path)
        states[name] = vars_
        state_info[name] = {
            'path': display_path(path), 'sha256': sha256(raw),
            'b19': vars_[0x19], 'randBitsWord': '0x%04x' % struct.unpack_from('<H', vars_, 0)[0],
            'phase': vars_[0x2a], 'clockWord': struct.unpack_from('<H', vars_, 2)[0],
            'personsInRoomWord': '0x%04x' % struct.unpack_from('<H', vars_, 0x12)[0],
        }

    def evaluate(cid: int, vars_: bytearray) -> bool:
        # Local evaluator kept independent of Condition.evaluate. Its input
        # slices come from parse_condit, whose IDs must match native IDs.
        data = by_index[cid].raw_bytes
        pos = 0

        def operand() -> int:
            nonlocal pos
            if pos >= len(data):
                return 0
            kind = data[pos]
            pos += 1
            if kind < 0x80:
                idx = data[pos]
                pos += 1
                return vars_[idx] if kind == 1 else struct.unpack_from('<H', vars_, idx)[0]
            if kind == 0x80:
                value = data[pos]
                pos += 1
                return value
            value = struct.unpack_from('<H', data, pos)[0]
            pos += 2
            return value

        left = operand()
        stack = []
        while pos < len(data):
            op = data[pos]
            pos += 1
            if op == 0xff:
                break
            if op & 0x80:
                stack.append((left, op))
                left = operand()
            else:
                right = operand()
                left = OPS[op & 0x1f][1](left, right) if (op & 0x1f) in OPS else 0
        if stack:
            acc = stack[0][0]
            for i, (_stored_left, op) in enumerate(stack):
                nxt = stack[i + 1][0] if i + 1 < len(stack) else left
                acc = OPS[op & 0x1f][1](acc, nxt) if (op & 0x1f) in OPS else 0
            left = acc
        return left != 0

    # --- Layer B: predicate sensitivity -------------------------------------
    sensitivity = {}
    for name, vars_ in states.items():
        row: dict[str, dict] = {}
        flipped = bytearray(vars_)
        flipped[0x19] = 0xff if vars_[0x19] == 0 else 0
        for cid in sorted(set(b19_ids) | set(rng_ids)):
            actual = evaluate(cid, vars_)
            b19_flip = evaluate(cid, flipped) != actual
            word_sensitive_bits = []
            if cid in rng_ids:
                base_lo = vars_[0]
                results = {}
                for lo in range(256):
                    probe = bytearray(vars_)
                    probe[0] = lo
                    results[lo] = evaluate(cid, probe)
                word_sensitive_bits = [b for b in range(8)
                                       if any(results[lo] != results[lo ^ (1 << b)] for lo in range(256))]
            row[str(cid)] = {'actual': actual, 'flipsWhenB19Toggled': b19_flip,
                             'randBitsSensitiveBits': word_sensitive_bits}
        sensitivity[name] = row

    # --- Layer C: said-agnostic first-match scan simulation ------------------
    def first_match(character: int, lists, vars_: bytearray):
        probe = bytearray(vars_)
        stage_speaker(probe, character)
        for lst in lists:
            for e in entries_by_list.get((character, lst), []):
                if e['condition'] == 0 or evaluate(e['condition'], probe):
                    return {'condition': e['condition'], 'sentence': e['sentence'], 'list': lst}
        return None

    def scan_selection(scan, vars_: bytearray):
        _name, kind, who, lists, _mask = scan
        probe = bytearray(vars_)
        if kind == 'clear':
            probe[0x19] = 0  # Conversation::start oneList=False (9EF5)
        out = {}
        chars = range(17) if who == 'each' else (
            [c for c in range(16) if probe[0x12] & (1 << c)] if who == 'present' else list(who))
        for ch in chars:
            sel = first_match(ch, lists, probe)
            if sel:
                out[str(ch)] = sel
        return out

    sim_flips = []
    for name, vars_ in states.items():
        toggled = bytearray(vars_)
        toggled[0x19] = 0xff if vars_[0x19] == 0 else 0
        word_zero = bytearray(vars_)
        struct.pack_into('<H', word_zero, 0, 0)
        for scan in SCANS:
            base = scan_selection(scan, vars_)
            for variant_name, variant in (('b19-toggled', toggled), ('randbits-zero', word_zero)):
                alt = scan_selection(scan, variant)
                if alt != base:
                    sim_flips.append({'state': name, 'scan': scan[0], 'variant': variant_name,
                                      'actual': base, 'variantSelection': alt})

    # --- Native oracle cross-check (optional, external fixture) --------------
    native = {'available': False}
    if not args.no_native and ORACLE_DIR.exists() and CODE_SEGMENT.exists():
        sys.path.insert(0, str(ORACLE_DIR))
        sys.path.insert(0, str(ORACLE_DIR / 'local-python'))
        from floppy_oracle import NativeDOS  # noqa: E402
        from inventory import directory, dune_dat, raw_table  # noqa: E402
        code = CODE_SEGMENT.read_bytes()
        raw_table_bytes, _ = directory(floppy, '.HSQ')
        table = dune_dat.unhsq(raw_table_bytes)
        snapshot_name = 'post-protest-saved'
        full = SNAPSHOTS[snapshot_name].read_bytes()
        if (sha256(code) != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba'
                or sha256(table) != '787d671866fcf9d1b8711698b4323ac66142ff69bf31ece7c66fde1c3ca0c190'
                or sha256(full) != '7c238381149c28a9a34fdcda0d98c753fce4e114ed45c136cc47a0df31c6f29c'):
            raise ValueError('Native oracle code, table or snapshot hash changed')
        oracle = NativeDOS(code, full, table, 'floppy')
        count = len(raw_table(table))
        # Condition IDs are one-based in both the directory and native oracle.
        def python_answers(vars_: bytearray):
            return {c.index: evaluate(c.index, vars_) for c in conds}
        vars_ = states[snapshot_name]
        py = python_answers(vars_)
        oracle_answers = {}
        for idx in range(1, count + 1):
            oracle_answers[idx] = oracle.evaluate(idx)
        mismatches = [c.index for c in conds if oracle_answers[c.index] != py[c.index]]
        if mismatches or count != len(conds):
            raise ValueError(f'Native condition IDs disagree: {mismatches}')
        flipped = bytearray(vars_)
        flipped[0x19] = 0xff if vars_[0x19] == 0 else 0
        oracle.set_state(bytes(flipped[:257]))
        py_flip = python_answers(flipped)
        oracle_flip_changed = sorted(c.index for c in conds
                                     if oracle.evaluate(c.index) != oracle_answers[c.index])
        py_flip_changed = sorted(c.index for c in conds if py_flip[c.index] != py[c.index])
        if oracle_flip_changed != py_flip_changed:
            raise ValueError('Native and Python spoken-line sensitivity differ')
        native = {
            'available': True,
            'codeSha256': sha256(code), 'snapshot': snapshot_name,
            'oracleIndexShiftVsConditVerify': 0,
            'agreementActual707': f'{len(conds) - len(mismatches)}/{len(conds)}',
            'agreementNote': 'Directory IDs and native oracle IDs are both one-based; all 707 were compared.',
            'b19FlipChangedPython': py_flip_changed,
            'b19FlipChangedOracleMapped': oracle_flip_changed,
        }

    # --- Layer D: retained native observer evaluations (DSEVAL) ----------------
    import re
    observer = {}
    target_ids = set(b19_ids) | set(rng_ids)
    for name, path in OBSERVER_LOGS.items():
        if not path.exists():
            continue
        lines = path.read_text(errors='replace').splitlines()
        hits = []
        evaluated = set()
        for i, ln in enumerate(lines):
            m = re.search(r'^\[\s*(\d+) ms\] DSEVAL .* id=(\d+) sentence=(\d+) .* rng=([0-9A-Fa-f]{4})', ln)
            if not m:
                continue
            cid = int(m.group(2))
            evaluated.add(cid)
            if cid not in target_ids:
                continue
            result = None
            for nxt in lines[i + 1:i + 3]:
                rm = re.search(r'DSBRANCH .* id=\d+ dx=([0-9A-Fa-f]{4})', nxt)
                if rm:
                    result = rm.group(1).upper()
                    break
            hits.append({'ms': int(m.group(1)), 'condition': cid,
                         'sentenceOneBased': int(m.group(3)), 'rngWord': m.group(4).upper(),
                         'resultDx': result})
        observer[name] = {'path': display_path(path), 'sha256': sha256(path.read_bytes()),
                          'evaluatedIds': sorted(evaluated), 'targetHits': hits}

    report = {
        'schema': 'des312-downstream/v2',
        'issue': 'DES-312 (follow-up to DES-290; DES-306 accounting, DES-307 observer, DES-309 fix at 82ec203)',
        'base': 'origin/main 82ec203 (PR#1 merged DES-308 1199eed + DES-309 431fb1b)',
        'limits': ('Evidence only; no ledger upgrades, no engine patch. Retained snapshots and static code '
                   'inventory; scan simulation is a said-agnostic heuristic, not a reachability bound: '
                   'without live DIALOGUE said flags it can produce false positives and false negatives. '
                   'Gameplay paired replays are reported separately in the MD companion.'),
        'structural': structural,
        'scans': [{'name': s[0], 'kind': s[1], 'lists': list(s[3]), 'mask': hex(s[4])} for s in SCANS],
        'states': state_info,
        'inventory': inventory,
        'sensitivity': sensitivity,
        'scanSimulationFlips': sim_flips,
        'nativeOracleCrossCheck': native,
        'nativeObserverEvaluations': observer,
    }
    if args.summary_only:
        report = {
            'schema': 'des312-downstream-summary/v2',
            'scope': 'Aggregate diagnostic only; not gameplay-parity or reachability evidence.',
            'conditionCount': len(conds),
            'spokenFlagConditionCount': len(b19_ids),
            'randomWordConditionCount': len(rng_ids),
            'snapshotCount': len(states),
            'observerLogCount': len(observer),
            'simulatedFlipCount': len(sim_flips),
            'nativeOracleAvailable': native.get('available', False),
            'nativeCodeSha256': native.get('codeSha256'),
            'nativeAgreement': native.get('agreementActual707'),
            'oracleIndexShift': native.get('oracleIndexShiftVsConditVerify'),
            'limitations': [
                'Said-agnostic scan simulation can have false positives and false negatives.',
                'Original and engine timing and random state were not synchronized.',
                'No gameplay condition is marked verified by this summary.',
            ],
        }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + '\n')
    print(f'wrote {args.out} states={len(states)} simFlips={len(sim_flips)} '
          f'native={native.get("available")} agreement={native.get("agreementActual707")}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
