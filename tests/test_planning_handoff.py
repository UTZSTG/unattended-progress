"""Offline simulations of the planning handoff table, not a live scheduler."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / 'references/planning-handoff.md').read_text(encoding='utf-8-sig')
ROWS = [[c.strip() for c in line.strip('|').split('|')]
        for line in DOC.splitlines() if line.startswith('| ')][1:]


def decide(fact, event='fresh', binding='verified', run='active'):
    for state, plan, kind, observation, action in ROWS:
        if all(rule == '*' or value in rule.split('/') for rule, value in
               zip((state, plan, kind, observation), (run, binding, event, fact))):
            return action
    raise ValueError('Incomplete decision table')


class PlanningHandoff(unittest.TestCase):
    def test_contract(self):
        for file in ('SKILL.md', 'references/diy-handoff.md', 'references/continuation.md'):
            self.assertIn('planning-handoff.md)', (ROOT / file).read_text(encoding='utf-8-sig'))
        for key in ('binding', 'run_id', 'step', 'target', 'input_version', 'attempt_id',
                    'event_id', 'job_id', 'goal_status', 'schedule_status'):
            self.assertIn(key, DOC)

    def test_legacy_fallback_rejected(self):
        self.assertEqual(decide('running', binding='native'), '只读核对归属')
        for failure in ('ambiguous', 'binding_changed', 'missing_bridge', 'unknown', 'invalid_format'):
            self.assertEqual(decide('running', binding=failure), '只读核对归属')

    def test_interrupted_then_recovered(self):
        self.assertEqual([decide(fact) for fact in ('uncertain', 'running', 'result', 'accepted')],
                         ['submission_pending', 'waiting_external', 'verifying', '核对阶段及余项'])

    def test_not_acceptance(self):
        self.assertEqual(decide('observed'), '只核对实际效果')
        self.assertEqual(decide('user_done'), 'verifying')
        self.assertEqual(decide('manual'), 'waiting_user')
        self.assertEqual(decide('blocked'), 'blocked')

    def test_authorization_precedes_manual_and_exclusive(self):
        from test_authorization import check
        from test_diy_handoff import route
        for rule, expected in [('即时确认', '等待本次确认'), ('接管', '停止该操作并交还用户'),
                               ('禁止', '不执行，不绕过')]:
            for manual in ('用户要求', '无'):
                gate = check(rule, '初始匹配')
                action = route('独占', manual, 'exclusive') if gate == '进入执行前核验' else gate
                self.assertEqual(action, expected)

    def test_desktop_wait_and_pending_are_separate(self):
        self.assertEqual(decide('desktop_wait'), '仅记录桌面等待条件')
        self.assertEqual(decide('desktop_wait', run='paused'), '保存现场等待恢复')
        self.assertEqual(decide('desktop_wait', run='stopped'), '停止并核对收尾')
        self.assertEqual(decide('desktop_wait', binding='unknown'), '只读核对归属')
        self.assertEqual([decide(fact) for fact in ('manual', 'uncertain', 'observed', 'running')],
                         ['waiting_user', 'submission_pending', '只核对实际效果', 'waiting_external'])

    def test_identity_or_replay(self):
        for event in ('stale', 'wrong_job', 'wrong_input', 'wrong_step', 'missing_id'):
            self.assertEqual(decide('accepted', event), '只读核对归属')
        self.assertEqual(decide('running', 'duplicate'), '忽略重复事件')

    def test_stop_precedes_callback_and_binding(self):
        for binding in ('verified', 'ambiguous'):
            for run, action in [('paused', '保存现场等待恢复'), ('stopped', '停止并核对收尾'),
                                ('completed', '仅核对收尾')]:
                self.assertEqual(decide('accepted', binding=binding, run=run), action)


if __name__ == '__main__':
    unittest.main(verbosity=2)
