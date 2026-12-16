"""Classify a scheduling decision. No host calls, approvals, timers or plan writes."""
import argparse
import json


def decide(action, request, phase, scope, prior, present_for):
    if action in ('read', 'view', 'handoff') or request != 'explicit':
        return 'skip'
    if phase == 'ready':
        return 'work_first'
    if prior != 'fresh' or scope == 'unknown':
        return 'reconcile'
    if action == 'create':
        eligible = phase == 'waiting' and scope == 'absent'
    elif action == 'update':
        eligible = phase in ('waiting', 'pausing') and scope == 'owned'
    elif action == 'delete':
        eligible = phase == 'finished' and scope == 'owned'
    else:
        return 'skip'
    if not eligible:
        return 'skip'
    if present_for != action:
        return 'cleanup_pending' if action == 'delete' else 'defer'
    return 'request_once'


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    changes = ('create', 'update', 'delete')
    parser.add_argument('action', choices=changes + ('read', 'view', 'handoff'))
    parser.add_argument('--request', choices=('none', 'deadline', 'monitor', 'explicit'), default='none')
    parser.add_argument('--phase', choices=('unknown', 'waiting', 'ready', 'pausing', 'finished'), default='unknown')
    parser.add_argument('--scope', choices=('unknown', 'absent', 'other', 'owned'), default='unknown')
    parser.add_argument('--prior', choices=('fresh', 'pending', 'unknown', 'denied', 'interrupted'), default='unknown')
    parser.add_argument('--present-for', choices=changes + ('none',), default='none')
    print(json.dumps({'decision': decide(**vars(parser.parse_args()))}))


if __name__ == '__main__':
    main()
