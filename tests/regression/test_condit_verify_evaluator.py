"""DES-314: condit_verify.Condition.evaluate must index raw_bytes from 0.

Regression for the absolute-offset bug: ``raw_bytes`` is already the
per-condition slice, so starting evaluation at ``self.offset`` (the
absolute CONDIT.HSQ table offset, ~1417+) read past the slice end and
returned False for every condition (0/707 True on the post-protest
snapshot; 666/707 False-False agreements vs the native oracle).

Index convention: condit_verify index ``i`` (1-based table order, as
used by DIALOGUE entries) corresponds to native oracle
``evaluate(i + 1)``. Condition 707 maps to oracle idx 708 (out of
range), leaving 706 comparable conditions. DES-309 probe ids are
oracle ids, i.e. cond + 1.
"""
import importlib.util
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()
CRYO = HOME / "Cryogenic-local"
SNAPSHOT = (
    CRYO
    / ".local/des290-ds19-focused-baseline-20261228/native/frames/saved.ds.bin"
)
ORACLE_DIR = CRYO / "notes/temp/des33-condition-parity/inventory"
CODE_SEGMENT = CRYO / "notes/temp/des253-credit-clock-dec07/floppy-code-segment.bin"


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


condit_verify = load_module("condit_verify_des314", "condit_verify.py")


class SyntheticIndexingTests(unittest.TestCase):
    def test_evaluate_starts_at_slice_origin_not_table_offset(self):
        # Single word-immediate operand (value 1) + terminator: True iff
        # evaluation reads from position 0. With offset=1417 the buggy
        # evaluator returned False (operand past end -> 0).
        cond = condit_verify.Condition(
            index=1, offset=1417, raw_bytes=b"\x81\x01\x00\xff", expression="synthetic"
        )
        self.assertTrue(cond.evaluate(condit_verify.GameState.new_game()))

    def test_evaluate_reads_state_variable_operand(self):
        # b[0x19] (kind 1, index 0x19), then 0xFF: True iff byte != 0.
        cond = condit_verify.Condition(
            index=2, offset=2000, raw_bytes=b"\x01\x19\xff", expression="synthetic"
        )
        state = condit_verify.GameState.new_game()
        self.assertFalse(cond.evaluate(state))
        state.set_b(0x19, 0xFF)
        self.assertTrue(cond.evaluate(state))


@unittest.skipUnless(
    (ROOT / "data/floppy/CONDIT.HSQ").exists()
    and SNAPSHOT.exists()
    and (ORACLE_DIR / "floppy_oracle.py").exists()
    and CODE_SEGMENT.exists(),
    "retained floppy data/snapshot/oracle fixtures absent",
)
class NativeOracleAgreementTests(unittest.TestCase):
    def test_fixed_evaluator_agrees_706_of_706_comparable(self):
        floppy = ROOT / "data/floppy"
        conds = condit_verify.parse_condit(
            condit_verify.unhsq((floppy / "CONDIT.HSQ").read_bytes())
        )
        self.assertEqual(len(conds), 707)
        full = SNAPSHOT.read_bytes()
        state = condit_verify.GameState.from_data_segment(full[:0x1500])

        sys.path.insert(0, str(ORACLE_DIR))
        sys.path.insert(0, str(ORACLE_DIR / "local-python"))
        from floppy_oracle import NativeDOS  # noqa: E402
        from inventory import directory, dune_dat, raw_table  # noqa: E402

        raw_table_bytes, _ = directory(floppy, ".HSQ")
        table = dune_dat.unhsq(raw_table_bytes)
        oracle = NativeDOS(CODE_SEGMENT.read_bytes(), full, table, "floppy")
        self.assertEqual(len(raw_table(table)), 707)

        comparable = 0
        agreed = 0
        for cond in conds:
            oracle_idx = cond.index + 1  # documented convention
            if oracle_idx < 1 or oracle_idx > 707:
                continue
            comparable += 1
            if cond.evaluate(state) == oracle.evaluate(oracle_idx):
                agreed += 1
        self.assertEqual(comparable, 706)
        self.assertEqual(agreed, 706)

    def test_buggy_all_false_signature_gone(self):
        floppy = ROOT / "data/floppy"
        conds = condit_verify.parse_condit(
            condit_verify.unhsq((floppy / "CONDIT.HSQ").read_bytes())
        )
        state = condit_verify.GameState.from_data_segment(SNAPSHOT.read_bytes()[:0x1500])
        self.assertGreater(sum(c.evaluate(state) for c in conds), 0)


if __name__ == "__main__":
    unittest.main()
