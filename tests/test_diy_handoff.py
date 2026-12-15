"""Exercise the decision table from the handoff reference without desktop access."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'references' / 'diy-handoff.md'
ROWS = [tuple(c.strip() for c in line.strip('|').split('|'))
        for line in DOC.read_text(encoding='utf-8-sig').splitlines()
        if line.startswith('| ')][1:]


def decide(task='未提交', entry='DIY', window='唯一且焦点有效', text='空行'):
    state = task, entry, window, text
    for row in ROWS:
        if len(row) != 5:
            raise ValueError(row)
        if all(rule in ('*', value) for rule, value in zip(row[:4], state)):
            return row[-1]
    raise ValueError(state)


class Handoff(unittest.TestCase):
    def test_reference_is_reachable(self):
        self.assertIn('(references/diy-handoff.md)', (ROOT / 'SKILL.md').read_text(encoding='utf-8'))

    def test_delayed_receipt_after_disconnect(self):
        transitions = [('未提交', 'DIY', '空行'), ('未提交', 'DIY', '已核对'),
                       ('待核', '项目', '已核对'), ('运行中', '不可用', '未知'),
                       ('已结束', '不可用', '未知')]
        self.assertEqual([decide(task, entry, text=text) for task, entry, text in transitions],
                         ['仅输入一次并刷新', '记录待核后单次提交并刷新', '只查原提交，禁止重提',
                          '查原作业回传', '验收产物与退出状态'])

    def test_outcomes_override_all_routes(self):
        for task, action in [('待核', '只查原提交，禁止重提'), ('运行中', '查原作业回传'),
                             ('已结束', '验收产物与退出状态')]:
            for route in ('项目', 'DIY', '不可用'):
                with self.subTest(task=task, route=route):
                    self.assertEqual(decide(task, route, text='已核对'), action)

    def test_entry_selection(self):
        self.assertEqual(decide(entry='项目'), '走项目预检')
        self.assertEqual(decide(entry='不可用'), '挂起该步，转独立工作')

    def test_stale_or_ambiguous_window(self):
        for window in ('失焦', '过期', '无窗口', '多个窗口'):
            for text in ('空行', '已核对'):
                self.assertEqual(decide(window=window, text=text), '重新定位并观察，不输入')

    def test_uncertain_echo(self):
        for text in ('未知', '不完整'):
            self.assertEqual(decide(text=text), '只核对输入与回执')

    def test_unknown_task_never_submits(self):
        self.assertEqual(decide(task='证据冲突', text='已核对'), '只核对证据')


AUTO = (ROOT / 'references/auto.md').read_text(encoding='utf8')


def route(pref='自动', manual='无', signal='shared', task='未提交'):
    rows = [line.strip('|').split('|') for line in AUTO.splitlines() if line.startswith('| ')][1:]
    for *rules, action in rows:
        if all(x.strip() == '*' or v in x.strip().split('/')
               for x, v in zip(rules, (task, pref, manual, signal))):
            return action.strip()
    raise ValueError('Missing Auto route')


class Auto(unittest.TestCase):
    def test_paste_without_desktop(self):
        for mode in ('后台', '自动'):
            for signal in ('unknown', 'shared', 'busy'):
                self.assertEqual(route(mode, '用户要求', signal), '一次人工交接')
            for signal in ('shared', 'busy', '持续不可用', '未检测'):
                self.assertEqual(route(mode, '适合', signal), '一次人工交接')

    def test_unknown_is_not_a_handoff_request(self):
        for mode in ('自动', '独占', '后台'):
            for signal in ('unknown', 'expired', 'occupied'):
                self.assertEqual(route(mode, '适合', signal), '保持后台')
            self.assertEqual(route(mode, '无', '持续不可用'), '保持后台')
            self.assertEqual(route(mode, '适合', '持续不可用', '待核'), '只核验原尝试')

    def test_no_replay(self):
        for pref in ('后台', '自动', '独占'):
            self.assertEqual(route(pref, '用户要求', task='待核'), '只核验原尝试')
        self.assertEqual(route('锁定', '用户要求'), '保持后台')

    def test_yield_before_action(self):
        for mode in ('自动', '独占', '后台'):
            for signal in ('冲突', '用户介入', '连续性不明', '冷却中'):
                self.assertEqual(route(mode, '无', signal), '保持后台')
                self.assertEqual(route(mode, '用户要求', signal, '待核'), '只核验原尝试')

    def test_lock_and_lease_are_independent(self):
        for signal in ('shared', 'exclusive', 'busy', 'unknown', 'expired'):
            self.assertEqual(route('锁定', '无', signal), '保持后台')
        self.assertEqual(route('独占', '无', 'shared'), '保持后台')
        self.assertEqual(route('独占', '无', 'exclusive', '待核'), '只核验原尝试')

    def test_yield_overrides_paste_and_new_lease(self):
        for signal in ('input_changed', 'foreground_changed', '许可失联', '写入失败', '回读不符', '旧冲突未核实'):
            with self.subTest(signal=signal):
                self.assertEqual(route('自动', '用户要求', signal), '保持后台')
                self.assertEqual(route('独占', '用户要求', signal, '待核'), '只核验原尝试')
        for restriction in ('锁定', '回读不符', '旧冲突未核实', '仅恢复值守'):
            self.assertEqual(route(restriction, '无', 'exclusive'), '保持后台')

    def test_first_unknown_then_independent_checkpoint(self):
        self.assertEqual([route('自动', '适合', signal) for signal in ('unknown', '持续不可用')],
                         ['保持后台', '一次人工交接'])
        self.assertEqual(route('后台', '适合', '持续不可用', '待核'), '只核验原尝试')
        self.assertEqual(route('自动', '用户要求', '未识别信号'), '保持后台')

    def test_no_escalation(self):
        self.assertEqual(route(), '共享只读')
        self.assertEqual(route('独占', signal='exclusive'), '单步独占')
        for signal in ('unknown', 'exclusive', 'busy', 'expired'):
            self.assertEqual(route(signal=signal), '保持后台')
        self.assertEqual(route('后台'), '保持后台')


if __name__ == '__main__':
    unittest.main(verbosity=2)
