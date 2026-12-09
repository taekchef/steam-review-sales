"""Independently check that every review layer names the same declared window."""
from __future__ import annotations


def window_key(record, keys=('app_id',)):
    return tuple(int(record[key]) if key == 'app_id' else str(record[key]) for key in keys)


def window_value(record):
    return (str(record['window_protocol_id']), int(record['window_start']), int(record['window_end']))


def make_window_lookup(counts, keys=('app_id',)):
    lookup = {}
    for record in counts.to_dict('records'):
        key = window_key(record, keys)
        if key in lookup:
            raise ValueError('Duplicate declared review window key: ' + repr(key))
        lookup[key] = window_value(record)
    return lookup


def assert_matching_window(record, lookup, keys=('app_id',)):
    key = window_key(record, keys)
    observed = window_value(record)
    if key not in lookup or observed != lookup[key]:
        raise ValueError('Review-layer window differs from count window for ' + repr(key) + ': ' + repr(observed))


def verify_table_windows(frame, lookup, keys=('app_id',)):
    for record in frame.to_dict('records'):
        assert_matching_window(record, lookup, keys)
