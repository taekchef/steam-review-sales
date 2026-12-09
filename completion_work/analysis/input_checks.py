"""Independently check that every review layer names the same declared window."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path


def require_export_ready(review_directory, primary=False):
    """A query-completion file is not the final corpus/QA readiness marker."""
    path = Path(review_directory) / ('primary_frame_ready.json' if primary else 'final_export_ready.json')
    if not path.is_file():
        raise ValueError('Final export and independent collection QA are not ready: ' + str(path))
    contents = json.loads(path.read_text())
    if not isinstance(contents, dict) or contents.get('ready') is False:
        raise ValueError('Review export readiness marker is not ready: ' + str(path))
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'contents': contents}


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
