#!/usr/bin/env python3
"""Corpus eligibility and aggregation, separate from the frozen text classifier.

An absent or whitespace-only body has no pain label. Its temporal/language
eligibility and its playtime may still be valid and are retained separately.
"""
from __future__ import annotations
import csv
import hashlib
import json
from pathlib import Path
import pain_features as frozen_dictionary
from input_checks import assert_matching_window

VERSION = frozen_dictionary.VERSION
AGGREGATION_VERSION = 'pain_nonempty_corpus_v1'


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def code_corpus(input_path: Path, output_dir: Path, dictionary=frozen_dictionary, window_lookup=None):
    output_dir.mkdir(parents=True, exist_ok=True)
    if input_path.suffix == '.jsonl':
        source = (json.loads(line) for line in input_path.open() if line.strip())
    else:
        source = csv.DictReader(input_path.open(encoding='utf-8-sig'))
    bygame = {}
    n_all = n_temporal = n_encoded = n_missing = 0
    with (output_dir / 'pain_review_labels.jsonl').open('w') as encoded, (output_dir / 'pain_missing_text_records.jsonl').open('w') as missing:
        for r in source:
            n_all += 1
            if window_lookup is not None:
                assert_matching_window(r, window_lookup)
            if not dictionary.truth(r.get('eligible_trilingual_unmodified')):
                continue
            n_temporal += 1
            appid = int(r['app_id'])
            stats = bygame.setdefault(appid, {'app_id': appid, 'pain_stable_eligible_n': 0, 'pain_missing_blank_n': 0, 'pain_text_n': 0, 'pain_tech_n': 0, 'pain_content_n': 0})
            stats['pain_stable_eligible_n'] += 1
            text = r.get('review_text')
            if not nonempty_text(text):
                stats['pain_missing_blank_n'] += 1
                n_missing += 1
                missing.write(json.dumps({'app_id': appid, 'recommendationid': str(r['recommendationid']), 'reason': 'missing_or_blank_body_no_pain_label', 'dictionary_applied': False}, ensure_ascii=False) + '\n')
                continue
            labels = dictionary.code_text(text)
            stats['pain_text_n'] += 1
            stats['pain_tech_n'] += int(labels['tech_label'])
            stats['pain_content_n'] += int(labels['content_label'])
            encoded.write(json.dumps({'app_id': appid, 'recommendationid': str(r['recommendationid']), 'language': r['language'], 'text_sha256': hashlib.sha256(text.encode()).hexdigest(), 'dictionary_version': dictionary.VERSION, 'corpus_aggregation_version': AGGREGATION_VERSION, **labels}, ensure_ascii=False) + '\n')
            n_encoded += 1
    rows = []
    for appid, row in sorted(bygame.items()):
        n = row['pain_text_n']
        row.update(pain_tech_share=row['pain_tech_n'] / n if n else None, pain_content_share=row['pain_content_n'] / n if n else None, dictionary_version=dictionary.VERSION)
        rows.append(row)
    fields = ['app_id', 'pain_stable_eligible_n', 'pain_missing_blank_n', 'pain_text_n', 'pain_tech_n', 'pain_content_n', 'pain_tech_share', 'pain_content_share', 'dictionary_version']
    with (output_dir / 'pain_game_features.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    lexicon = {'version': dictionary.VERSION, 'tech': dictionary.TECH, 'content': dictionary.CONTENT, 'negated_prefix': dictionary.NEGATED_PREFIX.pattern, 'kind': 'transparent_regex_weak_labels_not_human_ground_truth'}
    (output_dir / 'pain_dictionary.json').write_text(json.dumps(lexicon, ensure_ascii=False, indent=2) + '\n')
    summary = {'input': str(input_path), 'input_sha256': hashlib.sha256(input_path.read_bytes()).hexdigest(), 'all_records': n_all, 'stable_trilingual_records': n_temporal, 'encoded_nonempty_stable_trilingual_records': n_encoded, 'missing_or_blank_stable_trilingual_records': n_missing, 'games_with_eligible_text': sum(row['pain_text_n'] > 0 for row in rows), 'games_with_missing_or_blank_text': sum(row['pain_missing_blank_n'] > 0 for row in rows), 'dictionary_version': dictionary.VERSION, 'dictionary_code_sha256': hashlib.sha256(Path(dictionary.__file__).read_bytes()).hexdigest(), 'corpus_aggregation_version': AGGREGATION_VERSION, 'corpus_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'window_validation_code_sha256': hashlib.sha256((Path(__file__).parent / 'input_checks.py').read_bytes()).hexdigest(), 'all_input_windows_checked': window_lookup is not None, 'declared_window_count': len(window_lookup) if window_lookup is not None else None, 'human_validated': False, 'blank_is_not_zero_pain': True}
    (output_dir / 'pain_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(summary, ensure_ascii=False))
