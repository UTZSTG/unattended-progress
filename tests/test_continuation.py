"""Exercise the documented continuation rules without starting goals or timers."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'references' / 'continuation.md'
RULES = [tuple(cell.strip() for cell in line.strip('|').split('|'))
         for line in DOC.read_text(encoding='utf-8-sig').splitlines()
         if line.startswith('| ')][1:]


def decide(kind, phase, state, request='缺少'):
    actual = (kind, phase, state, request)
    for *pattern, action in RULES:
        if len(pattern) == 4 and all(p in ('*', a) for p, a in zip(pattern, actual)):
            return action
    raise ValueError('Missing continuation rule')


class Continuation(unittest.TestCase):
    def test_entrypoint(self):
        skill = (ROOT / 'SKILL.md').read_text(encoding='utf-8-sig')
        self.assertIn('(references/continuation.md)', skill)
        self.assertIn('按默认执行', skill)
        config = (ROOT / 'agents' / 'openai.yaml').read_text(encoding='utf-8-sig')
        prompt = next(line for line in config.splitlines() if 'default_prompt:' in line)
        for word in ('$unattended-progress', '持续目标', '每30分钟复查', '取消'):
            self.assertIn(word, prompt)
        self.assertIn('allow_implicit_invocation: false', config)

    def test_short_start_does_not_grant_new_capabilities(self):
        self.assertEqual(decide('目标', '执行', '无'), '不新建目标')
        self.assertEqual(decide('复查', '等待', '无'), '不新增定时复查')

    def test_goal_creation_then_reuse(self):
        self.assertEqual(decide('目标', '执行', '无', '明确'), '创建目标后回读')
        self.assertEqual(decide('目标', '等待', '匹配活动'), '复用目标')
        self.assertEqual(decide('目标', '执行', '匹配活动', '明确'), '复用目标')

    def test_only_schedule_for_wait(self):
        self.assertEqual(decide('复查', '执行', '无', '明确'), '不新增定时复查')
        self.assertEqual(decide('复查', '等待', '无', '明确'), '安排本对话复查并核验')
        self.assertEqual(decide('复查', '等待', '匹配活动', '明确'), '复用复查')

    def test_cannot_recreate_or_override(self):
        cases = {'冲突': '保留原状，不覆盖', '未知': '只查证，不重建',
                 '不可用': '说明限制，不创建', '预算耗尽': '报告限制，不扩额',
                 '已暂停': '等待明确恢复', '受阻': '核对阻塞与恢复条件',
                 '过期': '只查证，不重建'}
        for kind in ('目标', '复查'):
            for state, expected in cases.items():
                with self.subTest(kind=kind, state=state):
                    self.assertEqual(decide(kind, '等待', state, '明确'), expected)

    def test_late_callback_never_restarts(self):
        for phase, action in [('暂停', '停止推进并核对暂停'), ('收尾', '核对并收尾'),
                              ('待人工', '记录恢复条件，不轮询')]:
            for kind in ('目标', '复查'):
                for state in ('无', '匹配活动', '冲突'):
                    self.assertEqual(decide(kind, phase, state, '明确'), action)


if __name__ == '__main__':
    unittest.main(verbosity=2)
