"""Classify one verified PlanRelay check. Never start a run, load DIY or issue a lease."""
import argparse
from datetime import datetime
import json
import re
import sys


def version(value):
    if isinstance(value, str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,8})(?:[.](?:0|[1-9][0-9]{0,8})){2}', value):
        return tuple(map(int, value.split('.')))
    return ()


def desktop_ready(record):
    if not isinstance(record, dict) or record.get('mode') not in ('auto', 'exclusive'):
        return False
    if record.get('reason') != 'ready' or type(record.get('conflicts')) is not int or record['conflicts'] != 0:
        return False
    try:
        observed = datetime.fromisoformat(record['observed_at'])
        deadline = record['cooldown_until']
        return observed.tzinfo is not None and (deadline is None or datetime.fromisoformat(deadline) <= observed)
    except (KeyError, TypeError, ValueError):
        return False


def assess(data, binding, run, relay_version, diy_version=None, expected_step=None):
    def result(route, reason):
        return {'route': route, 'reason': reason}

    if (not isinstance(data, dict) or data.get('status') != 'verified'
            or data.get('mode') != 'relay' or data.get('writable') is not True):
        return result('stop', 'unverified')
    if not binding or not run or data.get('binding') != binding or data.get('run_id') != run:
        return result('stop', 'identity_mismatch')
    if data.get('state') != 'active':
        return result('stop', 'not_active')
    package, engine = version(relay_version), version(data.get('engine'))
    if package[:1] != (2,) or engine[:1] != (2,):
        return result('stop', 'relay_incompatible')
    revision = data.get('revision')
    if (type(revision) is not int or revision < 1 or not isinstance(data.get('step'), str)
            or not re.fullmatch('[1-9][0-9]*', data['step']) or 'pending' not in data):
        return result('stop', 'incomplete_check')
    if engine >= (2, 2, 0):
        total, phase = data.get('total'), data.get('phase')
        if (type(total) is not int or total < 1 or len(data['step']) > len(str(total))
                or int(data['step']) > total or not isinstance(phase, str) or not phase.strip()):
            return result('stop', 'invalid_phase')
    if data['pending'] is not None:
        return result('reconcile', 'pending')
    handoff = data.get('handoff')
    if handoff is not None and (not isinstance(handoff, dict) or handoff.get('step') != data['step']
                                or handoff.get('status') not in ('active', 'fallback')
                                or not all(isinstance(handoff.get(k), str) and handoff[k].strip()
                                           for k in ('previous', 'evidence'))):
        return result('reconcile', 'handoff')
    if expected_step is not None and data['step'] != expected_step:
        return result('stop', 'step_mismatch')
    if min(package, engine) < (2, 3, 0):
        return result('background', 'legacy_relay')
    if 'handoff' not in data or 'desktop' not in data:
        return result('stop', 'incomplete_check')
    desktop = data['desktop']
    if desktop is not None and not desktop_ready(desktop):
        return result('background', 'desktop_review')
    diy = version(diy_version)
    if not (0, 5, 1) <= diy < (0, 6, 0):
        return result('background', 'diy_unverified_or_incompatible')
    return result('auto_check', 'check_authorization_and_auto')


def goal_receipt(data, decision, args):
    """Report supplied host evidence separately from the business route. Never authorize creation."""
    state, request = args.goal_state, args.goal_request

    def report(relay, reason, hint=False):
        return dict(goal=state, relay=relay, reason=reason, hint=hint)

    if decision['route'] == 'stop':
        return dict(goal='unknown', relay='unverified', reason=decision['reason'], hint=False)
    handoff = data.get('handoff')
    if state in ('unknown', 'unconfirmed'):
        return report('unverified', state)
    if state == 'empty' and request == 'none' and handoff is None:
        return report('off', 'no_request', args.leaving)
    if decision['route'] == 'reconcile':
        return report('unverified', decision['reason'])
    if (state == 'empty' and request == 'build' and handoff is None
            and min(version(args.relay_version), version(data['engine'])) >= (2, 2, 0) and data['total'] > 1):
        return report('off', 'propose_relay')
    if state != 'stage_active':
        return report('off', 'declined' if state == 'empty' and request == 'declined' else state)
    if request != 'relay':
        return report('off', 'no_relay_request')
    if min(version(args.relay_version), version(data['engine'])) < (2, 2, 0) or data['total'] < 2:
        return report('off', 'ineligible_plan')
    if handoff is not None and handoff['status'] != 'active':
        return report('off', 'fallback')
    return report('verified', 'handoff_active' if handoff else 'first_active')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for arg in ('--binding', '--run', '--relay-version'):
        parser.add_argument(arg, required=True)
    parser.add_argument('--diy-version')
    parser.add_argument('--expected-step')
    parser.add_argument('--goal-request', choices=('unknown', 'none', 'declined', 'build', 'full', 'relay'), default='unknown')
    parser.add_argument('--goal-state', default='unknown', choices=(
        'unknown', 'empty', 'unavailable', 'unconfirmed', 'occupied', 'paused', 'blocked', 'full_active', 'stage_active'))
    parser.add_argument('--leaving', action='store_true')
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin.buffer)
    except (ValueError, RecursionError, OSError):
        data = None
    decision = assess(data, args.binding, args.run, args.relay_version, args.diy_version, args.expected_step)
    decision['goal_receipt'] = goal_receipt(data, decision, args)
    print(json.dumps(decision))
    return int(decision['route'] == 'stop')


if __name__ == '__main__':
    sys.exit(main())
