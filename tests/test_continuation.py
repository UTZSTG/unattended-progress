"""Exercise the documented continuation rules without starting goals or timers."""
import json
import subprocess
import sys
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
        if (kind == '接力') != (pattern[0] == '接力'):
            continue
        if len(pattern) == 4 and all(p in ('*', a) for p, a in zip(pattern, actual)):
            return action
    raise ValueError('Missing continuation rule')


def manage(action, scope, gate):
    for row in RULES:
        if len(row) == 4 and all(p in ('*', a) for p, a in zip(row[:3], (action, scope, gate))):
            return row[-1]
    raise ValueError('Missing management rule')


class Continuation(unittest.TestCase):
    def test_entrypoint(self):
        skill = (ROOT / 'SKILL.md').read_text(encoding='utf-8-sig')
        self.assertIn('(references/continuation.md)', skill)
        self.assertIn('按默认执行', skill)
        config = (ROOT / 'agents' / 'openai.yaml').read_text(encoding='utf-8-sig')
        prompt = next(line for line in config.splitlines() if 'default_prompt:' in line)
        for word in ('$unattended-progress', '持续目标', '按阶段创建并自动接力', '不安排定时复查'):
            self.assertIn(word, prompt)
        self.assertNotIn('每30分钟', prompt)
        self.assertNotIn('automation_update', prompt)
        self.assertIn('allow_implicit_invocation: false', config)

    def test_stalled_slot_is_not_permission(self):
        for phase in ('执行', '等待'):
            self.assertEqual(decide('目标', phase, '旧目标停滞', '明确'), '提示占用，等待用户处理')
            self.assertEqual(decide('目标', phase, '本次停滞', '明确'), '核对阻塞与恢复条件')
            self.assertEqual(decide('目标', phase, '用户称已删除', '明确'), '重新查询目标位')
        self.assertEqual(decide('目标', '暂停', '旧目标停滞', '明确'), '停止推进并核对暂停')
        self.assertEqual(decide('接力', 'creating', '用户称已删除', '明确'), '只核对，不重发')

    def test_recovery_checks_target_before_transition(self):
        for checkpoint in ('prepared', 'creating', 'active'):
            for fact in ('阶段不符', '其他运行', '目标已停滞', '缺少完成回执'):
                self.assertEqual(decide('接力', checkpoint, fact, '明确'), '只核对，不重发')

    def test_native_only_does_not_manage_schedules(self):
        for action in ('普通续跑', '新建', '核对', '变更', '清理'):
            self.assertEqual(manage(action, '无委托', '可执行'), '不调用')
        for history in ('本次专用', '已授权新建', '归属未知'):
            self.assertEqual(manage('普通续跑', history, '可执行'), '不调用')
            self.assertEqual(manage('核对', history, '可执行'), '只看已有证据')

    def test_management_requires_separate_authority(self):
        self.assertEqual(manage('新建', '已授权新建', '可执行'), '单次创建并核验')
        self.assertEqual(manage('新建', '本次专用', '可执行'), '不调用')
        for action in ('变更', '清理'):
            self.assertEqual(manage(action, '本次专用', '可执行'), '单次操作并核验')
            self.assertEqual(manage(action, '归属未知', '可执行'), '不调用')
            self.assertEqual(manage(action, '已授权新建', '可执行'), '不调用')

    def test_approval_never_retries_unattended(self):
        for action, scope in [('新建', '已授权新建'), ('变更', '本次专用'), ('清理', '本次专用')]:
            for state in ('离席有审批风险', '待审批', '拒绝', '结果未知'):
                self.assertEqual(manage(action, scope, state), '挂起，不重发')
            self.assertEqual(manage(action, scope, '未知状态'), '不调用')

    def test_only_verified_heartbeat_consumes_scheduled_check(self):
        for source in ('目标续跑', '人工消息', '来源不明'):
            self.assertEqual(decide('复查', '回调', source, '明确'), '不消费定时复查')
        for state in ('过期', '重复', '处理中', '身份不符'):
            self.assertEqual(decide('复查', '回调', state, '明确'), '不消费定时复查')
        self.assertEqual(decide('复查', '回调', '专用且新鲜', '明确'), '登记后核验一次')
        self.assertEqual(decide('复查', '回调', '专用且新鲜'), '不消费定时复查')

    def test_handoff_requires_verified_transition(self):
        for checkpoint, fact, result in (
            ('prepared', '完成回执且空槽', '写入 creating 并回读'),
            ('creating', '首次且空槽', '单次创建并回读'),
            ('creating', '匹配活动', '写入 active 并回读'),
            ('creating', '已证实未创建且不可用', '记录 fallback 并用消息显示'),
        ):
            self.assertEqual(decide('接力', checkpoint, fact, '明确'), result)
            self.assertEqual(decide('接力', checkpoint, fact), '只核对，不重发')

    def test_handoff_never_replays(self):
        for checkpoint in ('prepared', 'creating', 'fallback', 'active'):
            for fact in ('无', '中断后空槽', '未知', '已暂停', '冲突', '预算耗尽'):
                self.assertEqual(decide('接力', checkpoint, fact, '明确'), '只核对，不重发')

    def test_short_start_does_not_grant_new_capabilities(self):
        self.assertEqual(decide('目标', '执行', '无'), '不新建目标')
        self.assertEqual(decide('复查', '等待', '无'), '不新增定时复查')

    def test_goal_creation_then_reuse(self):
        self.assertEqual(decide('目标', '执行', '无', '明确'), '创建目标后回读')
        self.assertEqual(decide('目标', '等待', '匹配活动'), '复用目标')
        self.assertEqual(decide('目标', '执行', '匹配活动', '明确'), '复用目标')

    def test_only_schedule_for_wait(self):
        self.assertEqual(decide('复查', '执行', '无', '明确'), '不新增定时复查')
        self.assertEqual(decide('复查', '等待', '无', '明确'), '先做调度预检，不直接调用')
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


class Departure(unittest.TestCase):
    def gate(self, *args):
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8',
                            str(ROOT / 'scripts/schedule_gate.py'), *args],
                           capture_output=True, timeout=10, check=True)
        return json.loads(p.stdout)['decision']

    def test_g1_deadline_and_monitor_are_not_schedule_requests(self):
        for intent in ('deadline', 'monitor', 'none'):
            self.assertEqual(self.gate('create', '--request', intent, '--phase', 'waiting',
                                       '--scope', 'absent', '--present-for', 'create', '--prior', 'fresh'), 'skip')

    def test_g2_unattended_never_prompts(self):
        for action, scope in [('create', 'absent'), ('update', 'owned'), ('delete', 'owned')]:
            args = [action, '--request', 'explicit', '--scope', scope, '--prior', 'fresh',
                    '--phase', 'finished' if action == 'delete' else 'waiting']
            self.assertEqual(self.gate(*args), 'cleanup_pending' if action == 'delete' else 'defer')
            self.assertEqual(self.gate(*args, '--present-for', action), 'request_once')

    def test_g3_missing_receipt_or_identity_never_means_created(self):
        for state in ('pending', 'unknown', 'denied'):
            self.assertEqual(self.gate('create', '--request', 'explicit', '--phase', 'waiting',
                                       '--scope', 'absent', '--present-for', 'create', '--prior', state), 'reconcile')
        for scope in ('unknown', 'other', 'owned'):
            self.assertNotEqual(self.gate('create', '--request', 'explicit', '--phase', 'waiting',
                                          '--scope', scope, '--prior', 'fresh', '--present-for', 'create'), 'request_once')

    def test_g4_work_ready_precedes_management(self):
        for action in ('create', 'update', 'delete'):
            self.assertEqual(self.gate(action, '--request', 'explicit', '--phase', 'ready',
                                       '--scope', 'absent' if action == 'create' else 'owned',
                                       '--present-for', action), 'work_first')

    def test_g5_read_only_and_handoff_do_not_call_scheduler(self):
        for action in ('read', 'handoff', 'view'):
            self.assertEqual(self.gate(action, '--request', 'explicit', '--scope', 'owned',
                                       '--phase', 'waiting', '--present-for', 'create'), 'skip')
        self.assertEqual(decide('复查', '回调', '专用且新鲜', '明确'), '登记后核验一次')
        self.assertEqual(manage('普通续跑', '本次专用', '可执行'), '不调用')

    def test_g5_read_only_callback_is_report_only(self):
        self.assertEqual(decide('复查', '回调', '专用且新鲜', '仅只读'), '只读核验一次，仅报告')
        for state in ('过期', '重复', '处理中', '身份不符', '未知', '目标续跑'):
            self.assertEqual(decide('复查', '回调', state, '仅只读'), '不消费定时复查')
        self.assertEqual(decide('复查', '暂停', '专用且新鲜', '仅只读'), '停止推进并核对暂停')

    def test_g6_creation_confirmation_does_not_cover_cleanup(self):
        args = ['delete', '--request', 'explicit', '--phase', 'finished', '--prior', 'fresh', '--present-for', 'create']
        self.assertEqual(self.gate(*args, '--scope', 'owned'), 'cleanup_pending')
        self.assertEqual(self.gate(*args, '--scope', 'other'), 'skip')
        self.assertEqual(self.gate('update', '--request', 'explicit', '--scope', 'owned',
                                   '--phase', 'waiting', '--prior', 'fresh', '--present-for', 'create'), 'defer')

    def test_g7_late_return_reconciles_without_replay(self):
        args = ['create', '--request', 'explicit', '--scope', 'absent', '--present-for', 'create']
        self.assertEqual(self.gate(*args, '--phase', 'waiting'), 'reconcile')
        self.assertEqual(self.gate(*args, '--prior', 'fresh', '--phase', 'finished'), 'skip')
        self.assertEqual(self.gate(*args, '--phase', 'waiting', '--prior', 'interrupted'), 'reconcile')
        self.assertEqual(self.gate(*args, '--phase', 'ready', '--prior', 'interrupted'), 'work_first')
        self.assertEqual(self.gate('create'), 'skip')


if __name__ == '__main__':
    unittest.main(verbosity=2)
