#!/usr/bin/env python3
"""A mouth-check checkpoint must not hide a later engine failure."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_cd_mouths


class MouthRunnerTest(unittest.TestCase):
    def test_duncan_requires_ordered_lines_in_one_conversation(self):
        lines = ['Conversation: character 3, list 0', 'Dialogue: entry 1230, condition 161',
                 r'Voice: PD\PD010I.VOC', 'checkpoint duncan-voice',
                 'click left 160 80', 'Dialogue: entry 1250, condition 163', r'Voice: PD\PD015I.VOC',
                 'checkpoint duncan-next']
        self.assertTrue(check_cd_mouths.duncan_talk_complete(lines))
        self.assertFalse(check_cd_mouths.duncan_talk_complete(lines[:3] + lines[4:7] + [lines[3], lines[7]]))
        self.assertFalse(check_cd_mouths.duncan_talk_complete(lines[:4] + ['Conversation: over'] + lines[4:]))
        self.assertFalse(check_cd_mouths.duncan_talk_complete(lines[:4] + ['Conversation: character 5, list 0'] + lines[4:]))

    def test_nonzero_exit_after_checkpoint_is_a_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = check_cd_mouths.Runner(root / 'engine', root / 'runs', root / 'data')

            def fake_run(command, cwd, **kwargs):
                (Path(cwd) / 'saves' / 'dune-ios.log').write_text(
                    'Mouth: idle frame 2 of set 4 draws nothing above row 80\ncheckpoint talk\n')
                return subprocess.CompletedProcess(command, 42)

            check_cd_mouths.FAILED.clear()
            with mock.patch.object(check_cd_mouths.subprocess, 'run', side_effect=fake_run), contextlib.redirect_stdout(io.StringIO()):
                run = runner.run('crash-after-checkpoint', 'quit\n')
            self.assertIn('checkpoint talk', check_cd_mouths.log(run))
            self.assertTrue(any('draws nothing above row 80' in line for line in check_cd_mouths.log(run)))
            self.assertIn('crash-after-checkpoint: engine exits successfully', check_cd_mouths.FAILED)
            check_cd_mouths.FAILED.clear()


if __name__ == '__main__':
    unittest.main()
