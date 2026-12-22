#!/usr/bin/env python3
"""Prepare a read-only condition observer from the retained native host source.

This does not build or run the emulator, ship original game data, or establish
engine fidelity. It writes a new file and refuses to overwrite an existing one.
"""
import argparse
import hashlib
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, required=True, help='retained original-observer Program.cs')
parser.add_argument('--output', type=Path, required=True, help='new Program.cs path')
args = parser.parse_args()
source = args.source.read_bytes()
expected = '4e16ba43d4256c2f3a6b295c453c546b6e6321a5c5aa33974cdf09217e6f44c5'
if hashlib.sha256(source).hexdigest() != expected:
    parser.error('source does not match the retained observer; refusing to patch it')
text = source.decode('utf-8')
start = text.index('    private int _c686 = 0;')
end = text.index('        long c = _di.Machine.CpuState.Cycles;', start)
replacement = r'''    // Read-only, bounded natural-route selector and commit observations.
    private readonly HashSet<int> _batchSeen = new();
    private byte[]? _batchEntry;
    private int _batchId;
    private ushort _batchEntrySi;
    private ushort _batchTarget;
    private string? _batchTargetName;
    private bool _batchTextCaptured;
    private int _batchCount;

    private byte[] BatchSnapshot(uint d) {
        byte[] snap = new byte[0x10000];
        for (int i = 0; i < snap.Length; i++) snap[i] = _di.Machine.Memory.UInt8[d + (uint)i];
        return snap;
    }

    private void OnInstruction() {
        var regs = _di.Machine.CpuState;
        if (regs.CS == 0x170 && regs.DS == 0x103f) {
            uint d = (uint)regs.DS << 4;
            if (_batchTarget != 0 && _batchTargetName != null) {
                if (regs.IP == 0xa865 && !_batchTextCaptured) {
                    _batchTextCaptured = true;
                    File.WriteAllBytes(Path.Combine(_o.Out, _batchTargetName + "-text.ds.bin"), BatchSnapshot(d));
                }
                if ((regs.IP == 0xa870 && regs.SI == _batchTarget) ||
                    (regs.IP == 0xa885 && regs.SI == _batchTarget) ||
                    (regs.IP == 0xa8cb && regs.SI == _batchTarget + 4)) {
                    File.WriteAllBytes(Path.Combine(_o.Out, _batchTargetName + $"-ip{regs.IP:X4}.ds.bin"), BatchSnapshot(d));
                    Log($"BATCHBOUND name={_batchTargetName} cycle={regs.Cycles} ip={regs.IP:X4} si={regs.SI:X4} ax={regs.AX:X4} bx={regs.BX:X4} dx={regs.DX:X4} rngA={_di.Machine.Memory.UInt16[d+0xfc4a]:X4} rngB={_di.Machine.Memory.UInt16[d+0xfc48]:X4}");
                    if (regs.IP == 0xa8cb) { _batchTarget = 0; _batchTargetName = null; }
                }
            }
            if (regs.IP == 0xa7dd) {
                _batchId = regs.AX;
                _batchEntrySi = regs.SI;
                bool needed = _batchId > 0 && _batchId <= 707 && _batchCount < 512 &&
                              (!_batchSeen.Contains(_batchId * 2) || !_batchSeen.Contains(_batchId * 2 + 1));
                _batchEntry = needed ? BatchSnapshot(d) : null;
            } else if ((regs.IP == 0xa7e3 || regs.IP == 0xa7e8) && _batchEntry != null) {
                bool selected = regs.IP == 0xa7e8;
                int key = _batchId * 2 + (selected ? 1 : 0);
                if (_batchSeen.Add(key)) {
                    string name = $"condition{_batchId:D3}-{(selected ? "true" : "false")}-{++_batchCount:D3}";
                    File.WriteAllBytes(Path.Combine(_o.Out, name + "-entry.ds.bin"), _batchEntry);
                    Log($"BATCHENTRY name={name} id={_batchId} selected={(selected ? 1 : 0)} cycle={regs.Cycles} si={_batchEntrySi:X4} branchSI={regs.SI:X4} flags={_batchEntry[_batchEntrySi]:X2} sp={regs.SP:X4}");
                    if (selected && _batchTarget == 0) {
                        _batchTarget = regs.SI; _batchTargetName = name; _batchTextCaptured = false;
                    }
                }
                _batchEntry = null;
            }
        }
'''
with args.output.open('x', encoding='utf-8', newline='') as output:
    output.write(text[:start] + replacement + text[end:])
print('Prepared bounded read-only DOS floppy condition observer:', args.output)
