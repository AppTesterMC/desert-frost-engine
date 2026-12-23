#!/usr/bin/env python3
"""Compare staged floppy shipment arithmetic against original instructions."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ap = argparse.ArgumentParser(description=__doc__)
for name in ('code', 'seed', 'fixture', 'baseline-output', 'candidate-output',
             'baseline-provenance', 'candidate-provenance', 'baseline-probe',
             'candidate-probe', 'cd-baseline', 'cd-candidate', 'run-manifest',
             'candidate-story-object', 'candidate-archive'):
    ap.add_argument('--' + name, required=True, type=Path)
ap.add_argument('--unicorn-dir', type=Path)
args = ap.parse_args()
if args.unicorn_dir:
    sys.path.insert(0, str(args.unicorn_dir))
import unicorn
from unicorn import x86_const as x

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

recorded = json.loads(args.run_manifest.read_text())
for key in ('code', 'seed', 'fixture', 'baseline_output', 'candidate_output',
            'baseline_provenance', 'candidate_provenance', 'baseline_probe',
            'candidate_probe', 'cd_baseline', 'cd_candidate',
            'candidate_story_object', 'candidate_archive'):
    if recorded['sha256'][key] != sha(getattr(args, key)):
        raise SystemExit(f'{key} differs from retained run manifest')

code, seed = args.code.read_bytes(), args.seed.read_bytes()
if hashlib.sha256(code).hexdigest() != 'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba':
    raise SystemExit('unexpected original floppy code segment')
if len(seed) != 65536 or hashlib.sha256(seed).hexdigest() != '7018f573db716e09e3e1ed73af911d5c68f96fb3114fb938b1b6b73ea00e1d96':
    raise SystemExit('unexpected original memory snapshot')
for manifest_path, probe in ((args.baseline_provenance, args.baseline_probe),
                             (args.candidate_provenance, args.candidate_probe)):
    manifest = json.loads(manifest_path.read_text())
    if manifest['scene_fixture_sha256'] != sha(args.fixture) or manifest['instrumented_probe_sha256'] != sha(probe):
        raise SystemExit('probe or fixture differs from recorded provenance')
candidate_manifest = json.loads(args.candidate_provenance.read_text())
source = Path(__file__).resolve().parents[1] / 'third_party/scummvm/engines/dune/story.cpp'
if candidate_manifest['story_source_sha256'] != sha(source):
    raise SystemExit('candidate story source differs from recorded build')
linked = subprocess.check_output(['ar', '-p', str(args.candidate_archive), 'story.o'])
if hashlib.sha256(linked).hexdigest() != sha(args.candidate_story_object):
    raise SystemExit('candidate archive does not contain the separately compiled story object')

original = []
for stock in (0, 20, 54, 125):
    state = bytearray(seed)
    state[0xbf] = 0  # no previous short shipment
    for offset, value in ((0xa0, stock), (0xbc, 435), (0x1170, 7)):
        struct.pack_into('<H', state, offset, value)
    cpu = unicorn.Uc(unicorn.UC_ARCH_X86, unicorn.UC_MODE_16)
    cpu.mem_map(0x10000, 0x30000)
    cpu.mem_write(0x10000, code)
    cpu.mem_write(0x14340, b'\xc3')  # stub unrelated character-settle call
    cpu.mem_write(0x30000, bytes(state))
    for reg, value in ((x.UC_X86_REG_CS, 0x1000), (x.UC_X86_REG_DS, 0x3000),
                       (x.UC_X86_REG_SS, 0x3000), (x.UC_X86_REG_SP, 0xf000),
                       (x.UC_X86_REG_AX, 54), (x.UC_X86_REG_EFLAGS, 2)):
        cpu.reg_write(reg, value)
    cpu.emu_start(0x12878, 0x128c5, count=1000)
    if cpu.reg_read(x.UC_X86_REG_IP) != 0x28c5:
        raise SystemExit('original instruction boundary not reached')
    ds = bytes(cpu.mem_read(0x30000, 0x1200))
    original.append([stock, 54, struct.unpack_from('<H', ds, 0xa0)[0],
                     struct.unpack_from('<H', ds, 0x1170)[0], ds[0xbe]])

def rows(path):
    return [[int(value) for value in line.split()] for line in path.read_text().splitlines()]

before, after = rows(args.baseline_output), rows(args.candidate_output)
if (len(before) != 4 or
        any(len(row) != 5 or row[:2] != [stock, 54]
            for row, stock in zip(before, (0, 20, 54, 125))) or
        after != original or before[2:] != original[2:] or
        any(before[i] == original[i] for i in (0, 1))):
    raise SystemExit('original/engine arithmetic comparison failed')
cd_before, cd_after = rows(args.cd_baseline), rows(args.cd_candidate)
if (len(cd_before) != 4 or cd_before != cd_after or
        any(len(row) != 5 or row[:2] != [stock, 54]
            for row, stock in zip(cd_before, (0, 20, 54, 125)))):
    raise SystemExit('CD engine control changed')
print('PASS: four staged floppy arithmetic cases; baseline differs at low stock')
print('PASS: synthetic CD engine outputs unchanged')
print('LIMITS: character-settle stubbed; no native CD, natural campaign, RNG or complete state comparison')
