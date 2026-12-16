"""Offline feedback decisions, simulated host messages and time."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from feedback import checkpoint, title


class Feedback(unittest.TestCase):
    def test_six_stages_without_user_prompt(self):
        phases = ['诊断样本', '复核数据', '核对文献', '复算结果', '核验初稿', '准备答辩']
        messages = []
        for step, phase in enumerate(phases, 1):
            if checkpoint('accepted', 20) == 'report_now':
                messages.append(title(phase, step, len(phases)))
            self.assertEqual(checkpoint('accepted', evidence='recorded'), 'skip')
        self.assertEqual(len(messages), 6)
        self.assertEqual(messages[4:], ['[5/6] 核验初稿', '[6/6] 准备答辩'])
        self.assertEqual(title('完成论文与答辩材料'), '全程｜完成论文与答辩材料')

    def test_invalid_title_or_position(self):
        for label in ('', 'run 3a666896087943c6a6', 'thesis-followup', '任务｜run', '稿' * 25):
            with self.assertRaises(ValueError):
                title(label)
        for bounds in [(1, None), (7, 6), (0, 6)]:
            with self.assertRaises(ValueError):
                title('校对', *bounds)

    def test_long_phase_and_unchanged_wait(self):
        self.assertEqual(checkpoint('progress', 299), 'skip')
        self.assertEqual(checkpoint('progress', 300), 'brief')
        self.assertEqual(checkpoint('quiet', 599), 'skip')
        self.assertEqual(checkpoint('quiet', 600), 'status')
        self.assertEqual(checkpoint('quiet', 900, repeated=True), 'skip')
        self.assertEqual(checkpoint('quiet'), 'check_time')

    def test_question_and_new_block_do_not_wait(self):
        self.assertEqual(checkpoint('question', 1, repeated=True), 'reply_now')
        for event in ('artifact', 'blocked'):
            self.assertEqual(checkpoint(event, 2), 'report_now')
            self.assertEqual(checkpoint(event, 650, repeated=True), 'skip')

    def test_resume_after_compaction(self):
        for state in ('none', 'draft', 'uncertain'):
            self.assertNotEqual(checkpoint('accepted', evidence=state), 'record_sent')
        self.assertEqual(checkpoint('accepted', evidence='uncertain'), 'reconcile')
        self.assertEqual(checkpoint('accepted', evidence='sent'), 'record_sent')
        self.assertEqual(checkpoint('accepted', evidence='recorded'), 'skip')

    def test_cli_does_not_need_a_project_or_scheduler(self):
        cli = [sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'scripts/feedback.py')]
        data = subprocess.check_output(cli + ['--event', 'progress', '--elapsed', '301'], timeout=10)
        self.assertEqual(json.loads(data), {'action': 'brief'})
        self.assertNotEqual(subprocess.run(cli + ['--event', 'progress', '--elapsed', '-1'],
                                           capture_output=True, timeout=10).returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
