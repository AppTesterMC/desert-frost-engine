#!/usr/bin/env python3
"""DES-316: paired gameplay evidence for cond623 / chief-contact rng conditions
(560/561/578/610/611/622), simulation-diverged 31/271/381, plus divergences
found in passing (579, 32). Parses the retained paired-run logs under
/tmp/des316/runs (original Spice86 observer vs engine bb6fbd1b relinked copy)
and emits des316-paired.json. Evidence only; no ledger upgrades, no engine patch.

Usage: python3 scripts/des316_paired_evidence.py [--runs /tmp/des316/runs] [--out PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

TARGETS = [31, 32, 271, 272, 381, 560, 561, 578, 579, 610, 611, 622, 623, 624]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def native_parse(log: Path, from_ms: int = 0):
    """Per-click selections (DSBRANCH ip=A7E8) + target evaluations (DSEVAL+dx)."""
    lines = log.read_text(errors='replace').splitlines()
    inj, out = None, {'selections': [], 'targetEvals': []}
    pending = {}
    for ln in lines:
        m = re.match(r'\[\s*(\d+) ms\] (.*)', ln)
        if not m:
            continue
        ms, rest = int(m.group(1)), m.group(2)
        cm = re.search(r'click Left .*\(input\.script:(\d+)\)', rest)
        if cm:
            inj = int(cm.group(1))
        if ms < from_ms:
            continue
        em = re.search(r'DSEVAL .*id=(\d+) sentence=(\d+) flags=(\w+).*rng=([0-9A-Fa-f]{4})', rest)
        if em and int(em.group(1)) in TARGETS:
            pending[int(em.group(1))] = {'inputLine': inj, 'ms': ms, 'condition': int(em.group(1)),
                                          'sentenceOneBased': int(em.group(2)), 'flags': em.group(3),
                                          'rng': em.group(4).upper()}
        bm = re.search(r'DSBRANCH .*id=(\d+) dx=([0-9A-Fa-f]+) ip=(\w+)', rest)
        if bm:
            cid = int(bm.group(1))
            if cid in pending:
                pending[cid]['dx'] = bm.group(2).upper()
                pending[cid]['taken'] = bm.group(3) == 'A7E8'
                out['targetEvals'].append(pending.pop(cid))
            if bm.group(3) == 'A7E8':
                out['selections'].append({'inputLine': inj, 'ms': ms, 'condition': cid,
                                          'dx': bm.group(2).upper()})
    return out


def engine_parse(log: Path):
    out, line_no = [], None
    for ln in log.read_text(errors='replace').splitlines():
        sm = re.search(r'Script line (\d+):', ln)
        if sm:
            line_no = int(sm.group(1))
        dm = re.search(r'Dialogue: entry (\d+), condition (\d+), sentence (\d+), action (\d+), '
                       r'\d+ page\(s\): "(.*)"', ln)
        if dm:
            out.append({'inputLine': line_no, 'entry': int(dm.group(1)), 'condition': int(dm.group(2)),
                        'sentenceZeroBased': int(dm.group(3)), 'action': int(dm.group(4)),
                        'text': dm.group(5)[:60]})
    return out


def run_info(runs: Path, name: str):
    info = {}
    for side in ('native', 'engine'):
        d = runs / name / side
        info[side] = {'dir': str(d),
                      'prelaunch': json.loads((d / 'prelaunch.json').read_text()),
                      'result': json.loads((d / 'result.json').read_text())}
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--runs', type=Path, default=Path('/tmp/des316/runs'))
    ap.add_argument('--out', type=Path,
                    default=Path(__file__).resolve().parent.parent /
                    'docs/desert-frost/des-284/des316-paired.json')
    args = ap.parse_args()
    runs = args.runs

    pairs = {}
    for name in ('contact', 'leto', 'chani', 'ship'):
        nat_log = runs / name / 'native/frames/autoplay.log'
        eng_log = runs / name / 'engine/saves/dune-ios.log'
        pairs[name] = {
            'run': run_info(runs, name),
            'logSha256': {'nativeAutoplay': sha256(nat_log), 'engineDuneIos': sha256(eng_log)},
            'native': native_parse(nat_log, from_ms=19000 if name in ('contact', 'chani') else 6000),
            'engineSelections': engine_parse(eng_log),
        }

    report = {
        'schema': 'des316-paired/v1',
        'issue': 'DES-316 (follow-up to DES-290/DES-312; base origin/main 82ec203)',
        'engine': {
            'source': 'DES-309 branch 431fb1b build (dune code identical to 82ec203 per DES-312)',
            'binarySha256': 'bb6fbd1bb46da9fe57eb4849f9a724a990d2566fb675080a24b365dfee9b88f3',
            'runBinary': 'copy relinked to Cellar SDL2 2.32.10 (install_name_tool -change from '
                         'sdl2-compat; codesign) because the retained binary no longer gets a '
                         'dummy-video renderer under the current Homebrew sdl2-compat symlink. '
                         'Relinked copy sha256 in each run prelaunch.',
            'relinkedSha256': sha256(Path('/tmp/des316/scummvm-rel24')),
        },
        'limits': ('Evidence only; no ledger upgrades, no engine patch. Each continuation uses an '
                   'identical input.script SHA on both hosts, <=180 s/host (actuals in prelaunch/'
                   'result records). Engine has no per-evaluation log: engine-side evaluations are '
                   'inferred from sequential first-match walk-through (entry offsets in Dialogue '
                   'lines) — an entry passed over before the selected entry was evaluated false '
                   'unless said-skipped (said state known from prior selections in the same run). '
                   'Native observer rng= is the hook-sampled word at scan time; predicate operand '
                   'attribution from checkpoint DS dumps is unreliable because troop/speaker '
                   'staging is transient during scans (checkpoint dumps are post-scan states).'),
        'seedPairs': {
            'contact/chani': 'native seed = DES-309-route native save (focused-baseline drive '
                             'DUNE21S1.SAV), engine seed = DES-309-route engine save (D1 saves); '
                             'unpacked saves differ in exactly 2 bytes (DS:00-01 rand_bits word).',
            'leto': 'new game both sides (native prelude ESC-skip; engine dune_floppy_start=99).',
            'ship': 'identical seed file both sides (sha in prelaunch; chapter-17 route start per '
                    'des284 reply-provenance). Native first ship attempt crashed in the observer '
                    'host at the demand click (unhandled interrupt 0xF, 40272 ms); clean retry '
                    'completed 45/45 steps. Route nevertheless diverged from the retained Dec '
                    'capture on both hosts (see MD).',
        },
        'pairs': pairs,
        'verdicts': {
            '623': {'verdict': 'matched',
                    'basis': 'Evaluated in chief-contact ASK walk on both sides, false/false '
                             '(native dx=0000 ip=A7E3 at 3 scans, rng 293D/76A9/4537; engine walks '
                             'pass entry for cond623 and select cond624 at the equivalent clicks). '
                             'Selection evidence identical for 624.'},
            '560': {'verdict': 'matched', 'basis': 'Evaluated false both sides in contact walk '
                    '(native dx=0000 x3; engine never selects, walks to 579/624).'},
            '561': {'verdict': 'matched', 'basis': 'Evaluated false both sides (native dx=0000 x3 '
                    'rng 65CC/A498/4537; engine walk-through). Snapshot-true in contact-one per '
                    'DES-312 does not survive walk-evolved troop bytes; both sides agree false.'},
            '578': {'verdict': 'matched', 'basis': 'Evaluated false both sides (native dx=0000 x3; '
                    'engine walk-through to 624).'},
            '610': {'verdict': 'matched', 'basis': 'Evaluated false both sides (native dx=0000 x3; '
                    'engine walk-through).'},
            '611': {'verdict': 'matched', 'basis': 'Evaluated false both sides (native dx=0000 x3; '
                    'engine walk-through).'},
            '622': {'verdict': 'matched', 'basis': 'Evaluated false both sides (native dx=0000 x3; '
                    'engine walk-through). Phase gate (b[0x2a]==0x64) false at phase 79 both sides.'},
            '31': {'verdict': 'matched',
                   'basis': 'Verb-come (list5) scans for speaker Leto evaluated cond31 false/false '
                            'at 3 paired clicks (native dx=0000 x3, rng 956F/4445/407B; engine '
                            'walk-through entry414 passed at all 3 scans). Never selected either '
                            'side. Predicate rests on (b[0x1b]==0)|(w0&4) per DES-312 evaluator; '
                            'observer rng bit2 varies while native stays false, so w0-at-scan is '
                            'not the observer-sampled word — outcome evidence only.'},
            '271': {'verdict': 'matched (Chani normal-talk context) / still-unreached (Gurney '
                              'ship-talk selection context)',
                    'basis': 'Chani post-protest pair: cond271 evaluated false/false in normal-talk '
                             'searches (native explicit evals; engine walk-through selecting '
                             '372/382/386 identically). Ship context: DES-312 simulation predicted '
                             '271 first-match from talk1 snapshot on a fresh Gurney search, but '
                             'gameplay re-talk was not reached: retained Dec paired route shows the '
                             'Gurney conversation walk diverted into argument/bargain lines '
                             '(185/189/190/193) with 271/272 never evaluated (search offset never '
                             'reached list3 pos5 entries; b19=ff after first commit also blocks '
                             '271), and our bounded ship re-talk attempt broke at the demand '
                             'segment on both hosts (route timing divergence vs retained capture; '
                             'engine hall persons differ). Sequencing proof attempt recorded in MD.'},
            '381': {'verdict': 'matched',
                    'basis': 'Evaluated false/false in Chani normal-talk searches x2 and in the '
                             'verb-stay list6 scan (native explicit dx!=A7E8; engine walk-through). '
                             'Selections identical at every click (372, 382, 386, 393).'},
            '579 (found in passing)': {'verdict': 'diverged',
                    'basis': 'Chief-contact ASK walk: native selects cond579 (sentence307) at '
                             'walk clicks 26 and 41 (dx=FFFF, rng 65CC/A498), false at click 56 '
                             '(rng 4537); engine evaluates it false at every equivalent walk '
                             '(selects cond624 instead at click 26, shifting the cycle by one '
                             'click: engine 4-cycle 519/530/559/624 vs native 5-cycle '
                             '519/530/559/579/624). All selections before 579 (492/519/530/559) '
                             'matched. 579 does not read w[0x0] (DES-312 inventory: neither b19 '
                             'nor rng list); operands are troop-staging bytes whose eval-time '
                             'values are not in checkpoint dumps. Report for a fix task; mechanism '
                             'not established here.'},
            '32 (found in passing)': {'verdict': 'diverged (Leto verb2 selection)',
                    'basis': 'Leto verb-come scans: verb1 both select cond32 s34 (matched). '
                             'Verb2: native re-selects cond32 s34 (branch taken, dx=0004), engine '
                             'advances to cond1 s36. Verb3: both select cond1 s36 (matched). '
                             'cond32 = (b[0x1b]&3)==3; engine companionVerb increments b[0x1b] '
                             'after presentVerb (scene.cpp:5624 at 82ec203 code), so engine '
                             'b[0x1b] at verb2 scan differs from verb1 by one verb request while '
                             'native stays in the ==3 class. Report for a fix task.'},
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + '\n')
    print(f'wrote {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
