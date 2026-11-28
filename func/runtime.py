"""Terminal and argument validation helpers."""
import math
import os
import sys


def clear_screen():
    if sys.stdout.isatty() and os.environ.get('TERM'):
        print('\033[2J\033[H', end='')


def validate_scan(timeout, workers):
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('Timeout must be a positive finite number (seconds).')
    if type(workers) is not int or not 1 <= workers <= 1000:
        raise ValueError('Threads must be between 1 and 1000.')


def parse_ports(value):
    ports = set()
    for item in value.split(','):
        bounds = item.strip().split('-')
        if len(bounds) not in (1, 2) or not all(x.strip().isdigit() for x in bounds):
            raise ValueError('Invalid port list; use 22,80,443 or 20-80.')
        start, end = int(bounds[0]), int(bounds[-1])
        if not 1 <= start <= end <= 65535:
            raise ValueError('Ports must be in 1-65535 and ranges must be ascending.')
        ports.update(range(start, end + 1))
    return sorted(ports)
