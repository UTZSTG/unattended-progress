"""Read both installed decision tables; do not interact with the desktop."""
import unittest
from test_diy_handoff import ROOT, DOC, decide

AUTH = ROOT / 'references' / 'authorization.md'
RULES = [tuple(c.strip() for c in line.strip('|').split('|'))
         for line in AUTH.read_text(encoding='utf-8-sig').splitlines()
         if line.startswith('| ')][1:]


def check(requirement, evidence='无', scope='有效'):
    for rule_scope, rule_type, rule_evidence, action in RULES:
        if (rule_scope in ('*', scope) and rule_type in ('*', requirement)
                and rule_evidence in ('*', evidence)):
            return action
    raise ValueError('Missing rule')


class Authorization(unittest.TestCase):
    def test_links(self):
        for path in (ROOT / 'SKILL.md', DOC):
            link = AUTH.relative_to(path.parent).as_posix()
            self.assertIn(f'({link})', path.read_text(encoding='utf-8-sig'))

    def test_routine_local_checks_and_file_reads(self):
        self.assertEqual(check('常规'), '进入执行前核验')
        self.assertEqual(check('常规', scope='不足'), '挂起，补充范围授权')
        self.assertEqual(check('宿主审批', '本次确认'), '等待宿主批准')

    def test_upload_scope(self):
        self.assertEqual(check('可预授权', '初始匹配'), '进入执行前核验')
        self.assertEqual(check('可预授权', '已更换目的地'), '等待本次确认')
        self.assertEqual(check('可预授权', '本次确认'), '进入执行前核验')

    def test_gui_delete_requires_fresh_confirmation(self):
        for evidence in ('初始匹配', '上次确认', '页面提示', '无'):
            self.assertEqual(check('即时确认', evidence), '等待本次确认')
        self.assertEqual(check('即时确认', '本次确认'), '进入执行前核验')

    def test_no_confirmation_overrides_denial_or_takeover(self):
        for evidence in ('初始匹配', '本次确认', '无'):
            self.assertEqual(check('禁止', evidence), '不执行，不绕过')
            self.assertEqual(check('接管', evidence), '停止该操作并交还用户')

    def test_unknown_does_not_authorize(self):
        self.assertEqual(check('未分类', '本次确认'), '暂停该项，核实规则')
        self.assertEqual(check('常规', scope='未知'), '暂停该项，核实规则')

    def test_remote_confirmation_cannot_replay(self):
        def next_step(evidence, task):
            result = check('即时确认', evidence)
            return decide(task, 'DIY', text='已核对') if result == '进入执行前核验' else result
        self.assertEqual(next_step('初始匹配', '未提交'), '等待本次确认')
        self.assertEqual(next_step('本次确认', '待核'), '只查原提交，禁止重提')
        self.assertEqual(next_step('本次确认', '运行中'), '查原作业回传')


if __name__ == '__main__':
    unittest.main(verbosity=2)
