#!/usr/bin/env python3
"""Exercise check_all with isolated fake jobs, without a game build."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[2] / 'scripts' / 'check_all.sh'


class CheckAllRunnerTest(unittest.TestCase):
    def run_suite(self, job_body, *options):
        temp = tempfile.TemporaryDirectory(prefix='dune-check-all-test-')
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        scripts = root / 'repo' / 'scripts'
        scripts.mkdir(parents=True)
        shutil.copyfile(SOURCE, scripts / 'check_all.sh')
        files = {
            'test_dune_scummvm_sdl.sh': '#!/bin/sh\nexit 0\n',
            'check_other_releases.sh': '#!/bin/sh\necho "PASS other releases"\n',
            'check_test_first.sh': '#!/bin/sh\n' + job_body + '\n',
            'dune_regress.py': 'print("VERIFY PASSED")\n',
        }
        for name, body in files.items():
            path = scripts / name
            path.write_text(body)
            path.chmod(0o755)
        build = root / 'build'
        old = build / 'check-all'
        old.mkdir(parents=True)
        sentinel = old / 'previous-evidence'
        sentinel.write_text('keep this evidence\n')
        env = dict(os.environ, DUNE_LOCAL_BUILD_ROOT=str(build))
        result = subprocess.run(['sh', str(scripts / 'check_all.sh'), '--no-speedrun', '-j', '1', *options],
                                env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=30)
        return result, sentinel

    def test_passing_job_preserves_previous_run(self):
        result, sentinel = self.run_suite('echo "PASS test first"')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('[test_first] PASS test first', result.stdout)
        self.assertEqual(sentinel.read_text(), 'keep this evidence\n')

    def test_failing_job_fails_suite(self):
        result, sentinel = self.run_suite('echo "FAIL test first"; exit 1')
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('FAIL test_first', result.stdout)
        self.assertTrue(sentinel.exists())

    def test_skip_is_not_reported_as_all_passed(self):
        result, sentinel = self.run_suite('echo "SKIP test first: no fixture"')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('[test_first] SKIP', result.stdout)
        self.assertNotIn('ALL PASSED', result.stdout)
        self.assertTrue(sentinel.exists())

    def test_invalid_parallelism_is_rejected(self):
        for value in ('0', '-1', 'many'):
            result = subprocess.run(['sh', str(SOURCE), '-j', value], text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn('positive job count', result.stdout)

    def test_strict_skip_mode_fails_when_a_check_skips(self):
        result, sentinel = self.run_suite('echo "SKIP test first: no fixture"', '--fail-on-skip')
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('SOME CHECKS SKIPPED', result.stdout)
        self.assertTrue(sentinel.exists())


if __name__ == '__main__':
    unittest.main()
