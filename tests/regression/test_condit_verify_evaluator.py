"""DES-314: condit_verify.Condition.evaluate must index raw_bytes from 0.

Regression for the absolute-offset bug: ``raw_bytes`` is already the
per-condition slice, so starting evaluation at ``self.offset`` (the
absolute CONDIT.HSQ table offset, ~1417+) read past the slice end and
returned False for every condition (0/707 True on the post-protest
snapshot; 666/707 False-False agreements vs the native oracle).

Index convention: ``condit_verify`` and the native oracle both use the
same one-based condition ID. The table's first word is also its first
entry; skipping it shifts all IDs and produces a bogus final offset.
"""
import importlib.util
import hashlib
import json
import subprocess
import struct
import sys
import tempfile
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
    def test_parser_uses_first_directory_entry_for_condition_one(self):
        # The first word is both the directory size and the first offset.
        data = struct.pack('<HH', 4, 7) + b'\x80\x01\xff\x80\x00\xff'
        conds = condit_verify.parse_condit(data)
        self.assertEqual([c.offset for c in conds], [4, 7])
        self.assertEqual([c.evaluate(condit_verify.GameState.new_game()) for c in conds], [True, False])

    def test_ff_inside_an_operand_is_not_an_expression_terminator(self):
        # 255 != 255 is false; the first two 0xff bytes are operand data.
        expression = b'\x80\xff\x06\x80\xff\xff'
        # Duplicate offsets isolate operand termination from directory indexing.
        cond = condit_verify.parse_condit(struct.pack('<HH', 4, 4) + expression)[0]
        self.assertEqual(cond.raw_bytes, expression)
        self.assertFalse(cond.evaluate(condit_verify.GameState.new_game()))

    def test_ff_inside_a_word_immediate_is_not_a_terminator(self):
        expression = b'\x81\xff\x00\x00\x80\xff\xff'
        cond = condit_verify.parse_condit(struct.pack('<H', 2) + expression)[0]
        self.assertEqual(cond.raw_bytes, expression)
        self.assertTrue(cond.evaluate(condit_verify.GameState.new_game()))

    def test_malformed_directories_and_expressions_are_rejected(self):
        for data in (b'', b'\x02', b'\x03\x00\x00', struct.pack('<HH', 4, 3),
                     struct.pack('<H', 2) + b'\x81\x01'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                condit_verify.parse_condit(data)

    def test_legacy_ledger_is_not_silently_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'legacy.json'
            old = {'edition': 'floppy', 'total_conditions': 707, 'verified_count': 707}
            path.write_text(json.dumps(old))
            with self.assertRaisesRegex(ValueError, 'Legacy ledger'):
                condit_verify.load_ledger(path)
            self.assertEqual(json.loads(path.read_text()), old)
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/condit_verify.py'), temp,
                                     '--ledger', str(path), '--output', str(path)],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Legacy ledger', result.stderr)
            self.assertEqual(json.loads(path.read_text()), old)
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/condit_verify.py'), temp,
                                     '--output', str(path)],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Output already exists', result.stderr)
            self.assertEqual(json.loads(path.read_text()), old)

    def test_current_ledger_round_trip_has_parser_version(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'ledger.json'
            original = condit_verify.EditionLedger(edition='floppy', total_conditions=2)
            condit_verify.save_ledger(original, path)
            self.assertEqual(json.loads(path.read_text())['conditionParserVersion'], 2)
            self.assertEqual(condit_verify.load_ledger(path).to_dict(), original.to_dict())

    def test_downstream_output_path_is_explicit(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/des312_downstream_checks.py'), '--no-native'],
                                capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--out', result.stderr)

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
    def test_all_directory_offsets_and_expression_boundaries(self):
        sys.path.insert(0, str(ORACLE_DIR))
        from inventory import read_expression, raw_table  # noqa: E402

        data = condit_verify.unhsq((ROOT / 'data/floppy/CONDIT.HSQ').read_bytes())
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         '787d671866fcf9d1b8711698b4323ac66142ff69bf31ece7c66fde1c3ca0c190')
        conditions = condit_verify.parse_condit(data)
        offsets = raw_table(data)
        self.assertEqual(len(conditions), len(offsets))
        self.assertEqual(len(offsets), 707)
        embedded_ff = 0
        for cond, offset in zip(conditions, offsets):
            expected, _, _ = read_expression(data, offset)
            with self.subTest(condition=cond.index):
                self.assertEqual(cond.offset, offset)
                self.assertEqual(cond.raw_bytes, expected)
            if b'\xff' in expected[:-1]:
                embedded_ff += 1
        self.assertEqual(embedded_ff, 32)

    def test_fixed_evaluator_agrees_with_all_707_native_ids(self):
        floppy = ROOT / "data/floppy"
        conds = condit_verify.parse_condit(
            condit_verify.unhsq((floppy / "CONDIT.HSQ").read_bytes())
        )
        self.assertEqual(len(conds), 707)
        full = SNAPSHOT.read_bytes()
        self.assertEqual(hashlib.sha256(full).hexdigest(),
                         '7c238381149c28a9a34fdcda0d98c753fce4e114ed45c136cc47a0df31c6f29c')
        self.assertEqual(hashlib.sha256(CODE_SEGMENT.read_bytes()).hexdigest(),
                         'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba')
        sys.path.insert(0, str(ORACLE_DIR))
        sys.path.insert(0, str(ORACLE_DIR / "local-python"))
        from floppy_oracle import NativeDOS  # noqa: E402
        from inventory import directory, dune_dat, raw_table  # noqa: E402

        raw_table_bytes, _ = directory(floppy, ".HSQ")
        table = dune_dat.unhsq(raw_table_bytes)
        self.assertEqual(hashlib.sha256(table).hexdigest(),
                         '787d671866fcf9d1b8711698b4323ac66142ff69bf31ece7c66fde1c3ca0c190')
        oracle = NativeDOS(CODE_SEGMENT.read_bytes(), full, table, "floppy")
        self.assertEqual(len(raw_table(table)), 707)

        # Exercise values that affect real floppy conditions, not just the
        # captured snapshot. This is predicate coverage, not gameplay parity.
        for spoken in (0, 255):
            for random_word in (0, 0x1234, 0xffff):
                variant = bytearray(full)
                variant[0x19] = spoken
                struct.pack_into('<H', variant, 0, random_word)
                state = condit_verify.GameState.from_data_segment(variant[:0x1500])
                oracle.set_state(bytes(variant[:257]))
                for cond in conds:
                    with self.subTest(condition=cond.index, spoken=spoken, random=random_word):
                        self.assertEqual(cond.evaluate(state), oracle.evaluate(cond.index))

    def test_buggy_all_false_signature_gone(self):
        floppy = ROOT / "data/floppy"
        conds = condit_verify.parse_condit(
            condit_verify.unhsq((floppy / "CONDIT.HSQ").read_bytes())
        )
        state = condit_verify.GameState.from_data_segment(SNAPSHOT.read_bytes()[:0x1500])
        self.assertGreater(sum(c.evaluate(state) for c in conds), 0)


if __name__ == "__main__":
    unittest.main()
