#!/usr/bin/env python3
"""Check round-4 suite orchestration without an engine or proprietary data."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

WRAPPER = Path(__file__).resolve().parents[2] / 'scripts/check_dos_round4_fidelity.sh'


class Round4SuiteTest(unittest.TestCase):
    def run_suite(self, include_cd, failing='', feyd='none', postcure=False):
        temp = tempfile.TemporaryDirectory(prefix='dune-round4-suite-test-')
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        bin_dir = root / 'bin'
        bin_dir.mkdir()
        fake = bin_dir / 'python3'
        fake.write_text('''#!/bin/sh
if [ "$1" = -c ]; then exit 0; fi
printf 'renderer=%s %s\\n' "${SDL_RENDER_DRIVER:-}" "$*" >> "$TEST_LOG"
case "$1" in *"$TEST_FAIL"*) [ -z "$TEST_FAIL" ] || exit 1 ;; esac
echo "PASS fake check"
''')
        fake.chmod(0o755)
        build = root / 'build' / 'build-sdl-dune'
        build.mkdir(parents=True)
        (build / 'scummvm').write_text('#!/bin/sh\nexit 0\n')
        (build / 'scummvm').chmod(0o755)
        floppy = root / 'floppy'
        floppy.mkdir()
        (floppy / 'DUNEPRG.EXE').touch()
        cd = root / 'cd'
        cd.mkdir()
        if include_cd:
            (cd / 'DNCDPRG.EXE').touch()
            (cd / 'DUNE.DAT').touch()
        log = root / 'calls.log'
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ['PATH'],
                   DUNE_LOCAL_BUILD_ROOT=str(build.parent), DUNE_RUN_ROOT=str(root / 'runs'),
                   DUNE_DATA_FLOPPY=str(floppy), DUNE_DATA_CD=str(cd),
                   TEST_LOG=str(log), TEST_FAIL=failing)
        env.pop('SDL_RENDER_DRIVER', None)
        env.pop('DUNE_FEYD_START_SAVE', None)
        env.pop('DUNE_FEYD_FINAL_SAVE', None)
        env.pop('DUNE_POSTCURE_SAVE', None)
        if feyd in ('start', 'both'):
            env['DUNE_FEYD_START_SAVE'] = str(root / 'start.sav')
        if feyd == 'both':
            env['DUNE_FEYD_FINAL_SAVE'] = str(root / 'final.sav')
        if postcure:
            env['DUNE_POSTCURE_SAVE'] = str(root / 'postcure.sav')
        run = subprocess.run(['sh', str(WRAPPER)], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        return run, log.read_text().splitlines() if log.exists() else []

    def test_missing_cd_is_explicit_and_runs_floppy_cases(self):
        run, calls = self.run_suite(False)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn('SKIP round4 CD checks', run.stdout)
        self.assertIn('SKIP round4 floppy Feyd COMM', run.stdout)
        self.assertIn('SKIP other round4 checks', run.stdout)
        self.assertEqual(len(calls), 6, calls)
        self.assertTrue(all('renderer=software ' in call for call in calls), calls)
        self.assertEqual(sum('--recorded-input' in call for call in calls), 1)

    def test_a_failed_check_makes_the_suite_fail(self):
        run, calls = self.run_suite(True, 'check_troop_orders.py')
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn('FAIL round4 troop_orders', run.stdout)
        self.assertEqual(len(calls), 8, calls)
        self.assertEqual(sum('--recorded-input' in call for call in calls), 2)

    def test_feyd_check_runs_when_both_fixtures_are_supplied(self):
        run, calls = self.run_suite(False, feyd='both')
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(any('check_floppy_feyd_comm.py' in call and '--native-final-save' in call for call in calls), calls)
        self.assertNotIn('SKIP round4 floppy Feyd COMM', run.stdout)

    def test_incomplete_feyd_fixtures_fail(self):
        run, calls = self.run_suite(False, feyd='start')
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn('set both DUNE_FEYD_START_SAVE and DUNE_FEYD_FINAL_SAVE', run.stdout)
        self.assertFalse(any('check_floppy_feyd_comm.py' in call for call in calls))

    def test_postcure_check_runs_when_fixture_is_supplied(self):
        run, calls = self.run_suite(False, postcure=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(any('check_floppy_comm_variant.py' in call and '--save' in call for call in calls), calls)
        self.assertNotIn('SKIP round4 floppy post-cure COMM', run.stdout)

    def test_postcure_failure_fails_suite(self):
        run, calls = self.run_suite(False, 'check_floppy_comm_variant.py', postcure=True)
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn('FAIL round4 floppy post-cure COMM', run.stdout)


if __name__ == '__main__':
    unittest.main()
