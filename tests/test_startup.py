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

            start = call('init', '--goal', 'offline', '--phase', 'check')
            identity = ['--binding', start['binding'], '--run', start['run_id']]
            def inspect():
                data = call('check', *identity)
                result = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/startup.py'), *identity,
                                         '--relay-version', package, '--diy-version', plugin['version']],
                                        input=json.dumps(data).encode(), capture_output=True, check=True, timeout=10)
                return json.loads(result.stdout)['route']

            self.assertEqual(inspect(), 'auto_check')
            flags = ['--coordinated'] if version(start['engine']) >= (2, 4, 0) else []
            lock = call('desktop', *identity, *flags, '--revision', str(start['revision']), '--mode', 'locked',
                        '--reason', 'conflict', '--next-step', 'wait')
            self.assertEqual(inspect(), 'background')
            call('reserve', *identity, '--revision', str(lock['revision']), '--manual', '--attempt', 'a',
                 '--target', 'offline', '--input-version', '1')
            self.assertEqual(inspect(), 'reconcile')
            if flags:
                before = call('check', *identity)
                end = call('stop', *identity, '--revision', str(before['revision']))
                call('closeout', *identity, '--revision', str(end['revision']), '--after', '0',
                     '--goal-status', 'none', '--schedule-status', 'none', '--evidence', 'offline stop')
                final = call('check', *identity)
                self.assertEqual(final['closeout']['count'], 1)
                self.assertEqual(final['pending'], before['pending'])
                self.assertEqual(final['desktop'], before['desktop'])
                self.assertEqual(assess(final, start['binding'], start['run_id'], package)['route'], 'stop')


if __name__ == '__main__':
    unittest.main(verbosity=2)
