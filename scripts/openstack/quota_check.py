#!/usr/bin/env python3
import json
import sys


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def remaining(quota):
    if type(quota) is not dict or quota.keys() != {'limit', 'used'}:
        raise ValueError
    limit = quota['limit']
    used = quota['used']
    if type(limit) is not int or type(used) is not int or not 0 <= used <= limit:
        raise ValueError
    return limit - used


def main():
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    try:
        data = json.load(sys.stdin, object_pairs_hook=unique_object)
        if type(data) is not dict or data.keys() != {'vcpu', 'ram_gb', 'volume_gb'}:
            return 2
        result = {
            'vcpu': remaining(data['vcpu']),
            'ram_gb': remaining(data['ram_gb']),
            'volume_gb': remaining(data['volume_gb']),
        }
        output = json.dumps(result)
    except (ValueError, RecursionError, OSError):
        return 2
    print(output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
