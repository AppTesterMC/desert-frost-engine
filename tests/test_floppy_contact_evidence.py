#!/usr/bin/env python3
"""Reject incomplete contact evidence before comparing saved game state."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_floppy_contact_parity import require_successful_engine_save, sha


class EngineEvidenceTest(unittest.TestCase):
    def test_explicit_success_and_fresh_save_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            save = root / 'save'
            save.write_bytes(b'new save')
            saved = sha(save)
            result = root / 'result.json'
            for status in (None, 1, False):
                result.write_text(json.dumps({'exit_code': status, 'saved': saved}))
                with self.subTest(exit_code=status), self.assertRaises(ValueError):
                    require_successful_engine_save(root, save, 'old hash')
            result.write_text(json.dumps({'saved': saved}))
            with self.assertRaises(ValueError):
                require_successful_engine_save(root, save, 'old hash')
            result.write_text(json.dumps({'exit_code': 0, 'saved': saved}))
            require_successful_engine_save(root, save, 'old hash')
            with self.assertRaises(ValueError):
                require_successful_engine_save(root, save, saved)

            comparison = root / 'comparison.json'
            for passed in (None, False):
                comparison.write_text(json.dumps({'exit_code': 0, 'saved': saved, 'passed': passed}))
                with self.subTest(passed=passed), self.assertRaises(ValueError):
                    require_successful_engine_save(root, save, 'old hash')
            comparison.write_text(json.dumps({'exit_code': 0, 'saved': saved, 'passed': True}))
            require_successful_engine_save(root, save, 'old hash')


if __name__ == '__main__':
    unittest.main()
