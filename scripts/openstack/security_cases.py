#!/usr/bin/env python3
import json
import sys
from itertools import product


RUNNERS = ('build', 'review', 'staging', 'production')
NAMESPACES = ('review', 'staging', 'production')
EXPECTED = frozenset(product(RUNNERS, NAMESPACES))
FIELDS = frozenset(('runner', 'namespace', 'allowed'))


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate JSON key')
    return obj


def valid_row(row):
    return (
        isinstance(row, dict)
        and row.keys() == FIELDS
        and isinstance(row['runner'], str)
        and isinstance(row['namespace'], str)
        and type(row['allowed']) is bool
        and row['allowed'] == (row['runner'] == row['namespace'])
    )


def permission_pair(row):
    return row['runner'], row['namespace']


def main():
    try:
        rows = json.load(sys.stdin, object_pairs_hook=unique_object)
        if not isinstance(rows, list) or len(rows) != len(EXPECTED):
            return 1
        if not all(map(valid_row, rows)):
            return 1
        return 0 if set(map(permission_pair, rows)) == EXPECTED else 1
    except (ValueError, OSError, RecursionError, OverflowError):
        return 1


if __name__ == '__main__':
    sys.exit(main())
