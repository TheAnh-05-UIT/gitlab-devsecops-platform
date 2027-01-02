"""Validate the merged GitLab promotion contract from stdin (standard library only)."""
import json
import sys


def needs(job):
    names = job['needs']
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise ValueError('invalid job names')
    return set(names)


def valid(jobs):
    staging, production = jobs['staging'], jobs['production']
    before, after = needs(staging), needs(production)
    return (production['when'] == 'manual'
            and {'publish', 'staging'} <= after
            and 'publish' in before and 'production' not in before
            and staging.get('allow_failure', False) is False)


def reject_constant(_):
    raise ValueError('invalid JSON constant')


if __name__ == '__main__':
    try:
        passed = valid(json.load(sys.stdin, parse_constant=reject_constant))
    except (KeyError, TypeError, ValueError, RecursionError):
        passed = False
    sys.exit(0 if passed else 1)
