"""Read-only checkpoint advice. No clock, scheduler, chat or plan writes."""
import argparse
import json
import re


def title(label, step=None, total=None):
    """Validate a human-written outcome, never derive it from an opaque plan ID."""
    label = ' '.join(label.split())
    if (not label or len(label) > 24 or re.search(
            r'(?i)[0-9a-f]{8,}|[a-z]+[-_][a-z]+|[|｜/\\]|\b(?:run|uuid|binding)\b', label)):
        raise ValueError('use a short outcome without paths or internal identifiers')
    if step is None and total is None:
        return '全程｜' + label
    if not (type(step) is int and type(total) is int and 1 <= step <= total):
        raise ValueError('invalid phase')
    return f'[{step}/{total}] {label}'


def checkpoint(event, elapsed=None, evidence='none', repeated=False):
    """Evidence and deduplication must refer to this specific event in this run."""
    if evidence == 'sent':
        return 'record_sent'
    if evidence == 'recorded':
        return 'skip'
    if event == 'question':
        return 'reply_now'
    if evidence == 'uncertain':
        return 'reconcile'
    if event in ('accepted', 'artifact', 'blocked'):
        return 'skip' if repeated else 'report_now'
    if elapsed is None:
        return 'check_time'
    if event == 'progress' and not repeated and elapsed >= 300:
        return 'brief'
    if elapsed >= 600 and not repeated:
        return 'status'
    return 'skip'


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument('--label')
    action.add_argument('--event', choices=('question', 'accepted', 'artifact', 'blocked', 'progress', 'quiet'))
    p.add_argument('--step', type=int)
    p.add_argument('--total', type=int)
    p.add_argument('--elapsed', type=int)
    p.add_argument('--evidence', choices=('none', 'draft', 'uncertain', 'sent', 'recorded'), default='none')
    p.add_argument('--repeated', action='store_true')
    args = p.parse_args()
    if args.label is not None:
        try:
            result = dict(title=title(args.label, args.step, args.total))
        except ValueError as exc:
            p.error(str(exc))
    else:
        if args.elapsed is not None and args.elapsed < 0:
            p.error('elapsed seconds must be nonnegative')
        result = dict(action=checkpoint(args.event, args.elapsed, args.evidence, args.repeated))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
