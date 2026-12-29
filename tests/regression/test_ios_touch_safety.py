"""Protect user files when preparing simulator touch tests."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/ios_touch.py'
spec = importlib.util.spec_from_file_location('ios_touch_safety', SCRIPT)
ios_touch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ios_touch)
spec = importlib.util.spec_from_file_location('dune_r5_harness_safety', ROOT / 'scripts/dune_r5_harness.py')
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class TouchSafetyTests(unittest.TestCase):
    def test_game_harness_preserves_nonempty_output(self):
        with tempfile.TemporaryDirectory() as temp:
            sentinel = Path(temp) / 'keep.txt'
            sentinel.write_text('keep')
            with self.assertRaises(FileExistsError):
                harness.run('engine', temp, 'floppy', [])
            self.assertEqual(sentinel.read_text(), 'keep')

    def test_simulator_build_rejects_unowned_nonempty_root(self):
        with tempfile.TemporaryDirectory() as temp:
            sentinel = Path(temp) / 'keep.txt'
            sentinel.write_text('keep')
            env = dict(os.environ, DUNE_LOCAL_BUILD_ROOT=temp, DUNE_IOS_FRAMEWORKS=temp)
            result = subprocess.run(['/bin/sh', str(ROOT / 'scripts/build_dune_scummvm_ios_simulator.sh')],
                                    capture_output=True, text=True, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('not empty or marked as tool-owned', result.stderr)
            self.assertEqual(sentinel.read_text(), 'keep')

    def test_new_cd_harnesses_refuse_existing_output_directories(self):
        cases = {
            'check_cd_voices.py': ['--data', 'unused'],
            'check_cd_mouths.py': ['--data', 'unused'],
            'check_cd_opening.py': [],
            'check_dos_narrator_voices.py': [],
            'check_known_glitches.py': [],
        }
        with tempfile.TemporaryDirectory() as temp:
            sentinel = Path(temp) / 'keep.txt'
            sentinel.write_text('keep')
            for name, options in cases.items():
                with self.subTest(script=name):
                    result = subprocess.run([sys.executable, str(ROOT / 'scripts' / name),
                                             'unused-engine', temp, *options],
                                            capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('FileExistsError', result.stderr)
                    self.assertEqual(sentinel.read_text(), 'keep')

    def test_existing_output_files_are_preserved_before_simulator_access(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'recording.png'
            output.write_bytes(b'keep')
            result = subprocess.run([sys.executable, str(SCRIPT), 'app', 'steps', temp],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('OUT_FOLDER must be empty', result.stderr)
            self.assertEqual(output.read_bytes(), b'keep')

    def test_reserved_savegames_rejected_before_simulator_access(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, str(SCRIPT), 'app', 'steps',
                                     str(Path(temp) / 'out'), '--data', 'Savegames=' + temp],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('non-reserved', result.stderr)

    def test_keep_running_rejected_before_simulator_access(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, str(SCRIPT), 'app', 'steps', temp, '--keep-running'],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('preserving simulator settings', result.stderr)

    def test_build_cache_preserves_root_and_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sentinel = root / 'keep.txt'
            sentinel.write_text('keep')

            def fake_build(command, **kwargs):
                derived = Path(command[command.index('-derivedDataPath') + 1])
                products = derived / 'Build/Products'
                products.mkdir(parents=True, exist_ok=True)
                (products / 'test.xctestrun').write_text('fixture')
                return subprocess.CompletedProcess(command, 0)

            with mock.patch.object(ios_touch.subprocess, 'run', side_effect=fake_build) as run:
                first = ios_touch.build_test('test-device', temp)
                self.assertEqual(first, ios_touch.build_test('test-device', temp))
                self.assertEqual(run.call_count, 1)
            self.assertEqual(sentinel.read_text(), 'keep')
            self.assertIn(root / 'dune-ios-touch-builds', Path(first).parents)

    def test_existing_simulator_data_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            documents = root / 'container/Documents'
            old = documents / 'game/keep.txt'
            old.parent.mkdir(parents=True)
            old.write_text('keep')
            source = root / 'source'
            source.mkdir()
            args = ['ios_touch.py', 'app', 'steps', str(root / 'out'),
                    '--data', 'game=' + str(source)]

            def fake_run(*command, **kwargs):
                return str(root / 'container') if 'get_app_container' in command else ''

            with mock.patch.object(sys, 'argv', args), \
                    mock.patch.object(ios_touch, 'device', return_value='device'), \
                    mock.patch.object(ios_touch, 'run', side_effect=fake_run) as run:
                with self.assertRaisesRegex(SystemExit, 'destination already exists'):
                    ios_touch.main()
            self.assertFalse(any('uninstall' in call.args for call in run.call_args_list))
            self.assertEqual(old.read_text(), 'keep')

    def test_config_paths_cannot_escape_documents(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            documents = root / 'Documents'
            documents.mkdir()
            (documents / 'link').symlink_to(root, target_is_directory=True)
            self.assertEqual(ios_touch.document_path(str(documents), '/game.ini'),
                             str((documents / 'game.ini').resolve()))
            for name in ('../outside.ini', 'link/outside.ini', '/'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    ios_touch.document_path(str(documents), name)

    def test_existing_settings_restored_after_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'Preferences'
            original = b'[scummvm]\nmute=false\nmusic_volume=200\n'
            path.write_bytes(original)
            new = Path(temp) / 'new.ini'
            with self.assertRaisesRegex(RuntimeError, 'failure'):
                with ios_touch.temporary_settings() as silence:
                    silence(str(path))
                    silence(str(new))
                    self.assertIn(b'mute=true', path.read_bytes())
                    raise RuntimeError('failure')
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(new.exists())


if __name__ == '__main__':
    unittest.main()
