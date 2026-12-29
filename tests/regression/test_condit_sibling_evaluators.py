"""DES-318: sibling evaluators must index raw_bytes from 0 (DES-314 pattern).

Regression for the copy-paste bug in ``condit_compare.Condition.evaluate``
and ``condit_outcome_verify.Condition.evaluate``: both started evaluation
at ``self.offset`` (the absolute CONDIT.HSQ table offset) while indexing
the per-condition ``raw_bytes`` slice, reading past the slice end and
returning False for every condition. ``condit_compare``'s all-False
0/707==0/707 comparisons were therefore vacuous, and any ledger fed by
these evaluators (e.g. ``condit_update_ledger`` / the floppy 707/707
claim in ``condition-outcome-ledger-full.json``) must be rebuilt, not
trusted. This test does not rebuild any ledger.

Index convention (same as DES-314): sibling index ``i`` (1-based table
order, as used by DIALOGUE entries) corresponds to native oracle
``evaluate(i + 1)``; condition 707 maps out of range, leaving 706
comparable conditions on the post-protest snapshot.
"""
import importlib.util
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

SIBLINGS = ("condit_compare.py", "condit_outcome_verify.py")


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_siblings():
    return [
        (filename, load_module(f"sibling_des318_{i}", filename))
        for i, filename in enumerate(SIBLINGS)
    ]


class SyntheticIndexingTests(unittest.TestCase):
    def test_evaluate_starts_at_slice_origin_not_table_offset(self):
        for filename, module in load_siblings():
            with self.subTest(module=filename):
                # Word-immediate operand (value 1) + terminator: True iff
                # evaluation reads from position 0. With offset=1417 the
                # buggy evaluator returned False.
                cond = module.Condition(
                    index=1, offset=1417, raw_bytes=b"\x81\x01\x00\xff",
                    expression="synthetic",
                )
                self.assertTrue(cond.evaluate(module.GameState()))

    def test_evaluate_reads_state_variable_operand(self):
        for filename, module in load_siblings():
            with self.subTest(module=filename):
                # b[0x19] (kind 1, index 0x19), then 0xFF.
                cond = module.Condition(
                    index=2, offset=2000, raw_bytes=b"\x01\x19\xff",
                    expression="synthetic",
                )
                state = module.GameState()
                self.assertFalse(cond.evaluate(state))
                state.vars[0x19] = 0xFF
                self.assertTrue(cond.evaluate(state))


@unittest.skipUnless(
    (ROOT / "data/floppy/CONDIT.HSQ").exists()
    and SNAPSHOT.exists()
    and (ORACLE_DIR / "floppy_oracle.py").exists()
    and CODE_SEGMENT.exists(),
    "retained floppy data/snapshot/oracle fixtures absent",
)
class NativeOracleAgreementTests(unittest.TestCase):
    def test_fixed_evaluators_agree_706_of_706_comparable(self):
        floppy = ROOT / "data/floppy"
        full = SNAPSHOT.read_bytes()

        sys.path.insert(0, str(ORACLE_DIR))
        sys.path.insert(0, str(ORACLE_DIR / "local-python"))
        from floppy_oracle import NativeDOS  # noqa: E402
        from inventory import directory, dune_dat, raw_table  # noqa: E402

        raw_table_bytes, _ = directory(floppy, ".HSQ")
        table = dune_dat.unhsq(raw_table_bytes)
        oracle = NativeDOS(CODE_SEGMENT.read_bytes(), full, table, "floppy")
        self.assertEqual(len(raw_table(table)), 707)

        for filename, module in load_siblings():
            with self.subTest(module=filename):
                conds = module.parse_condit(
                    module.unhsq((floppy / "CONDIT.HSQ").read_bytes())
                )
                self.assertEqual(len(conds), 707)
                state = module.GameState()
                state.vars[:0x1500] = full[:0x1500]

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
        for filename, module in load_siblings():
            with self.subTest(module=filename):
                conds = module.parse_condit(
                    module.unhsq((floppy / "CONDIT.HSQ").read_bytes())
                )
                state = module.GameState()
                state.vars[:0x1500] = SNAPSHOT.read_bytes()[:0x1500]
                self.assertGreater(sum(c.evaluate(state) for c in conds), 0)


if __name__ == "__main__":
    unittest.main()
