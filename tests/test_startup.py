"""Offline checks. Cross-project tests use only explicitly selected trusted copies."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from startup import assess, version

CHECK = dict(status='verified', mode='relay', writable=True, state='active', engine='2.3.0',
             binding='project', run_id='run', revision=1, step='1', total=2, phase='verify', pending=None, desktop=None, handoff=None)


def route(data=CHECK, package='2.3.2', diy='0.5.1'):
    return assess(data, 'project', 'run', package, diy)['route']


class GoalReceipt(unittest.TestCase):
    def inspect(self, request='unknown', state='unknown', leaving=False, **patch):
        args = ['--goal-request', request, '--goal-state', state] + (['--leaving'] if leaving else [])
        p = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/startup.py'),
                            '--binding', 'project', '--run', 'run', '--relay-version', '2.4.0', *args],
                           input=json.dumps(dict(CHECK, **patch)).encode(), capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)['goal_receipt']

    def test_documented_startup_examples(self):
        # Check the coordinator's classification examples, not natural-language understanding.
        doc = (ROOT / 'references/startup.md').read_text(encoding='utf8')
        examples = doc.split('| 实际消息 |')[1].split('\n\n')[0].splitlines()[2:]
        expected = {'全权交给你，我去睡觉，值守到明早十一点': ('none', True), '按默认执行': ('none', False),
                    '按默认开始，自行建立目标按计划推进': ('build', False),
                    '值守并创建接力目标': ('relay', False), '全权值守，创建阶段目标并自动接力': ('relay', False),
                    '只创建全程目标，不接力': ('full', False), '我去睡觉，不要创建目标': ('declined', False)}
        for row in examples:
            message, request, leaving, timer = (item.strip() for item in row.strip('|').split('|'))
            receipt = self.inspect(request, 'empty', leaving == '是')
            self.assertEqual((request, receipt['hint']), expected.pop(message))
            self.assertEqual(timer, '否')
        self.assertFalse(expected)

    def test_unspecified_goal_mode_proposes_without_claiming_relay(self):
        proposal = self.inspect('build', 'empty', total=6)
        self.assertEqual((proposal['reason'], proposal['relay']), ('propose_relay', 'off'))
        for state in ('full_active', 'stage_active', 'occupied', 'unknown', 'unconfirmed', 'paused'):
            receipt = self.inspect('build', state)
            self.assertNotEqual(receipt['reason'], 'propose_relay')
            self.assertNotEqual(receipt['relay'], 'verified')
        for patch in (dict(total=1), dict(engine='2.1.0'), dict(pending={'manual': True})):
            self.assertNotEqual(self.inspect('build', 'empty', **patch)['reason'], 'propose_relay')

    def test_departure_including_manual_pending(self):
        for pending in (None, {'manual': True}):
            result = self.inspect('none', 'empty', True, pending=pending)
            self.assertEqual(result, dict(goal='empty', relay='off', reason='no_request', hint=True))
        self.assertFalse(self.inspect('declined', 'empty', True)['hint'])
        self.assertFalse(self.inspect('none', 'empty')['hint'])
        self.assertFalse(self.inspect('none', 'empty', True, handoff={'status': 'creating'})['hint'])

    def test_unknown_and_failure_never_show_relay(self):
        self.assertEqual(self.inspect()['relay'], 'unverified')
        for state in ('unknown', 'unavailable', 'occupied', 'empty', 'paused', 'blocked', 'unconfirmed'):
            result = self.inspect('relay', state, True)
            self.assertNotEqual(result['relay'], 'verified')
            self.assertFalse(result['hint'])
            self.assertEqual(result['goal'], state)

    def test_only_matching_stage_with_request_can_show_relay(self):
        self.assertEqual(self.inspect('relay', 'stage_active')['relay'], 'verified')
        self.assertEqual(self.inspect('full', 'stage_active')['relay'], 'off')
        self.assertEqual(self.inspect('relay', 'full_active')['relay'], 'off')
        for patch in (dict(total=1), dict(pending={'manual': True}), dict(engine='2.1.0')):
            self.assertNotEqual(self.inspect('relay', 'stage_active', **patch)['relay'], 'verified')

    def test_transition_needs_both_host_and_plan_readback(self):
        for status in ('prepared', 'creating', 'fallback', 'active'):
            record = dict(status=status, step='2', previous='old', evidence='ok')
            for state in ('unknown', 'empty', 'stage_active'):
                result = self.inspect('relay', state, step='2', handoff=record)
                self.assertEqual(result['relay'] == 'verified', status == 'active' and state == 'stage_active')
        self.assertNotEqual(self.inspect('relay', 'stage_active', handoff=record)['relay'], 'verified')


class Startup(unittest.TestCase):
    def test_no_implicit_start(self):
        self.assertIn('allow_implicit_invocation: false', (ROOT / 'agents/openai.yaml').read_text(encoding='utf8'))
        self.assertIn('references/startup.md', (ROOT / 'SKILL.md').read_text(encoding='utf8'))

    def test_check_identity_and_lifecycle(self):
        for key, bad in [('binding', 'other'), ('run_id', 'old'), ('status', 'saved'), ('mode', 'legacy'),
                         ('writable', False), ('revision', True), ('state', 'paused'), ('state', 'stopped'),
                         ('state', 'completed'), ('state', 'unknown')]:
            with self.subTest(key=key, bad=bad):
                self.assertEqual(route(dict(CHECK, **{key: bad})), 'stop')
        for key in CHECK:
            self.assertNotEqual(route({k: v for k, v in CHECK.items() if k != key}), 'auto_check')

    def test_new_engine_stage_identity(self):
        data = dict(CHECK, engine='2.4.0', phase='verify', total=2)
        self.assertEqual(route(data, package='2.4.0', diy='0.5.2'), 'auto_check')
        for patch in [dict(total=True), dict(step='3'), dict(phase=' '), dict(total=None)]:
            self.assertEqual(route(dict(data, **patch)), 'stop')
        self.assertEqual(assess(data, 'project', 'run', '2.4.0', '0.5.2', expected_step='2')['route'], 'stop')
        self.assertEqual(route(dict(data, state='completed', phase=None, step=None)), 'stop')

    def test_relay_compatibility(self):
        for version in ('1.9.0', '3.0.0', '2.3', '2.3.0-rc', '', None, 2):
            self.assertEqual(route(dict(CHECK, engine=version)), 'stop')
            self.assertEqual(route(package=version), 'stop')
        for version in ('2.0.0', '2.1.9', '2.2.0'):
            self.assertEqual(route(dict(CHECK, engine=version)), 'background')
            self.assertEqual(route(package=version), 'background')
        self.assertEqual(route(dict(CHECK, engine='2.10.0')), 'auto_check')

    def test_missing_or_unverified_desktop(self):
        for diy in (None, '', '0.5.0', '0.6.0', '0.5.1-dev', '1.0.0'):
            self.assertEqual(route(diy=diy), 'background')
        self.assertEqual(route(diy='0.5.10'), 'auto_check')
        for desktop in ({'mode': 'locked'}, {'mode': 'auto', 'conflicts': 1}, {}, 'unknown'):
            self.assertEqual(route(dict(CHECK, desktop=desktop)), 'background')

    def test_resolved_handoff_still_checks_desktop_and_versions(self):
        for status in ('active', 'fallback'):
            data = dict(CHECK, handoff=dict(status=status, step='1', previous='old', evidence='verified'))
            self.assertEqual(route(data, diy=None), 'background')
            self.assertEqual(route(dict(data, desktop={'mode': 'locked'})), 'background')
            self.assertEqual(route(data), 'auto_check')
            data['handoff']['step'] = '2'
            self.assertEqual(route(data), 'reconcile')

    def test_old_or_invalid_cooldown_never_grants_control(self):
        ready = dict(mode='auto', reason='ready', conflicts=0, observed_at='2026-12-15T09:00:00+00:00')
        for deadline in ('2026-12-15T09:00:01+00:00', 'invalid', '2026-12-15T08:00:00'):
            self.assertEqual(route(dict(CHECK, desktop=dict(ready, cooldown_until=deadline))), 'background')
        ready['cooldown_until'] = '2026-12-15T08:58:00+00:00'
        self.assertEqual(route(dict(CHECK, desktop=ready)), 'auto_check')

    def test_pending_before_fallback(self):
        for key in ('pending', 'handoff'):
            for item in ({}, False, {'manual': True}, {'status': 'creating'}, {'status': 'active', 'step': '1'}):
                self.assertEqual(route(dict(CHECK, **{key: item}), diy=None), 'reconcile')
        self.assertEqual(route(dict(CHECK, state='paused', pending={})), 'stop')

    def test_bad_input_is_not_echoed(self):
        p = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/startup.py'), '--binding',
                            'project', '--run', 'run', '--relay-version', '2.3.2'], input=b'bad-private-input',
                           capture_output=True, timeout=10)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout)['route'], 'stop')
        self.assertNotIn(b'bad-private-input', p.stdout + p.stderr)


@unittest.skipUnless(os.environ.get('TEST_PLAN_RELAY') and os.environ.get('TEST_DIY_PLUGIN'),
                     'Set both trusted test directories for the integration fixture')
class Integration(unittest.TestCase):
    def test_real_cli_and_plugin_contract(self):
        relay, diy = (Path(os.environ[k]) for k in ('TEST_PLAN_RELAY', 'TEST_DIY_PLUGIN'))
        self.assertTrue(relay.is_absolute() and diy.is_absolute())
        policy = (relay / 'agents/openai.yaml').read_text(encoding='utf8')
        self.assertIn('allow_implicit_invocation: true', policy)
        skill = (relay / 'SKILL.md').read_text(encoding='utf8')
        package = re.search(r'(?m)^  version: "([0-9.]+)"', skill)[1]
        plugin = json.loads((diy / '.codex-plugin/plugin.json').read_bytes())
        self.assertEqual(plugin['name'], 'DIYcomputer-use')
        for folder, file in [(relay, 'references/binding.md'), (diy, 'skills/computer-use/SKILL.md'),
                             (ROOT, 'references/planning-handoff.md')]:
            self.assertIn('binding, run_id, step, target, input_version, attempt_id, event_id, observed_at, '
                          'window, effect, job_id, evidence, next_check', (folder / file).read_text(encoding='utf8'))
        with tempfile.TemporaryDirectory() as tmp:
            def call(*args):
                result = subprocess.run([sys.executable, '-I', '-B', str(relay / 'scripts/relay.py'), *args,
                                         '--root', tmp], cwd=tmp, env=dict(os.environ, PLAN_ID='', PWF_PLAN_ROOT=''),
                                        capture_output=True, check=True, timeout=10)
                return json.loads(result.stdout)

            start = call('init', '--goal', 'offline', '--phase', 'check', '--phase', 'verify')
            identity = ['--binding', start['binding'], '--run', start['run_id']]
            def inspect(*args):
                data = call('check', *identity)
                result = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/startup.py'), *identity,
                                         '--relay-version', package, '--diy-version', plugin['version'], *args],
                                        input=json.dumps(data).encode(), capture_output=True, check=True, timeout=10)
                return json.loads(result.stdout)['goal_receipt' if args else 'route']

            self.assertEqual(inspect(), 'auto_check')
            # Real PlanRelay transitions, with simulated host observations only.
            if version(start['engine']) >= (2, 2, 0):
                args = ('--goal-request', 'relay', '--goal-state')
                self.assertEqual(inspect(*args, 'stage_active')['reason'], 'first_active')
                current = call('accept', *identity, '--revision', str(start['revision']),
                               '--handoff', 'offline-first', '--evidence', 'checked')
                for outcome in ('creating', 'active'):
                    self.assertEqual(inspect(*args, 'stage_active')['relay'], 'unverified')
                    current = call('handoff', *identity, '--revision', str(current['revision']),
                                   '--outcome', outcome, '--evidence', 'offline simulation')
                self.assertEqual(inspect(*args, 'unknown')['relay'], 'unverified')
                self.assertEqual(inspect(*args, 'stage_active')['reason'], 'handoff_active')
            flags = ['--coordinated'] if version(start['engine']) >= (2, 4, 0) else []
            lock = call('desktop', *identity, *flags, '--revision', str(call('check', *identity)['revision']), '--mode', 'locked',
                        '--reason', 'conflict', '--next-step', 'wait')
            self.assertEqual(inspect(), 'background')
            call('reserve', *identity, '--revision', str(lock['revision']), '--manual', '--attempt', 'a',
                 '--target', 'offline', '--input-version', '1')
            self.assertEqual(inspect(), 'reconcile')
            if flags:
                before = call('check', *identity)
                saved = call('note', *identity, '--revision', str(before['revision']),
                             '--note', 'schedule=deferred; work=verify original receipt')
                current = call('check', *identity)
                self.assertEqual(current['revision'], saved['revision'])
                self.assertEqual(current['pending'], before['pending'])
                self.assertEqual(inspect(), 'reconcile')
                end = call('stop', *identity, '--revision', str(current['revision']))
                call('closeout', *identity, '--revision', str(end['revision']), '--after', '0',
                     '--goal-status', 'none', '--schedule-status', 'cleanup_pending', '--evidence', 'offline stop')
                final = call('check', *identity)
                self.assertEqual(final['closeout']['count'], 1)
                self.assertEqual(final['closeout']['last']['schedule_status'], 'cleanup_pending')
                self.assertEqual(final['revision'], end['revision'])
                self.assertEqual(final['pending'], before['pending'])
                self.assertEqual(final['desktop'], before['desktop'])
                self.assertEqual(assess(final, start['binding'], start['run_id'], package)['route'], 'stop')


if __name__ == '__main__':
    unittest.main(verbosity=2)
