#!/usr/bin/env python3
"""Build a final, cross-frame delivery manifest without network requests."""
import collections, csv, hashlib, json
from pathlib import Path
import collect_full_reviews as core

BASE = Path(__file__).resolve().parent
FRAMES = ['primary', 'actual_supplement', 'external_net_supplement',
          'provider_supplement', 'verified_early_paid_supplement']


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def main():
    all_apps, all_windows = set(), set()
    result, total_network = {}, collections.Counter()
    for name in FRAMES:
        out = BASE if name == 'primary' else BASE / name
        marker = out / ('primary_frame_ready.json' if name == 'primary' else 'final_export_ready.json')
        assert marker.exists(), f'Final export marker missing for {name}'
        qa = json.loads((out / 'independent_recompute_qa.json').read_text())
        assert qa['pass'], f'Independent QA failed for {name}'
        raw_qa = json.loads((out / 'gap_raw_coverage_qa.json').read_text())
        assert raw_qa['pass'], f'Raw coverage proof QA failed for {name}'
        counts = core.read_csv(out / 'firstweek_counts.csv')
        features = core.read_csv(out / 'negative_game_features.csv')
        keys = {(int(r['app_id']), int(r['window_start']), int(r['window_end'])) for r in counts}
        apps = {key[0] for key in keys}
        all_apps |= apps
        all_windows |= keys
        network = collections.Counter()
        attempt_statuses, receipt_statuses = collections.Counter(), collections.Counter()
        stamps = []
        for path in (out / 'raw').glob('*.json'):
            receipt = json.loads(path.read_text())
            network['new_raw_receipts'] += 1
            receipt_statuses[str(receipt.get('http_status'))] += 1
            for attempt in receipt.get('attempts', []):
                network['recorded_network_attempts'] += 1
                attempt_statuses[str(attempt.get('http_status', 'exception'))] += 1
                if attempt.get('error'):
                    network['attempts_with_error'] += 1
                if attempt.get('at_utc'):
                    stamps.append(attempt['at_utc'])
        total_network.update(network)
        files = ['firstweek_counts.csv', 'negative_game_features.csv', 'negative_reviews_all_languages.jsonl',
                 'pagination_receipts.csv', 'independent_recompute_qa.json', 'gap_raw_coverage_qa.json', marker.name]
        if (out / 'gap_raw_coverage_qa_by_partition.csv').exists():
            files.append('gap_raw_coverage_qa_by_partition.csv')
        files += [p.name for p in out.glob('*.parquet')]
        summary = json.loads((out / ('final_data_summary.json' if name == 'primary' else 'completion.json')).read_text())
        gap_path = out / 'gap_verification_summary.json'
        gap = json.loads(gap_path.read_text()) if gap_path.exists() else {}
        result[name] = {
            'directory': str(out.relative_to(BASE)), 'windows': len(keys), 'distinct_games': len(apps),
            'firstweek_count_success_windows': sum(r['window_query_success'] == 'True' for r in counts),
            'explicit_zero_firstweek_windows': sum(r['window_query_success'] == 'True' and r['window_total_reviews'] == '0' for r in counts),
            'complete_negative_windows': sum(r['negative_retrieval_complete'] == 'True' for r in features),
            'partial_negative_windows': sum(r['negative_retrieval_complete'] == 'False' for r in features),
            'negative_not_applicable_windows': sum(r['negative_retrieval_complete'] == '' for r in features),
            'returned_review_records_including_window_repetitions': sum(int(r['negative_reviews_retrieved_unique']) for r in features),
            'stable_trilingual_records_including_window_repetitions': sum(int(r['trilingual_negative_reviews_not_modified_after_week1']) for r in features),
            'eligible_nonempty_pain_texts_including_window_repetitions': sum(int(r['eligible_nonempty_pain_texts']) for r in features),
            'eligible_blank_pain_texts_including_window_repetitions': sum(int(r['eligible_pain_text_missing_or_blank']) for r in features),
            'eligible_playtime_records_including_window_repetitions': sum(int(r['eligible_negative_reviews_with_playtime']) for r in features),
            'eligible_above_week_playtime_records_including_window_repetitions': sum(int(r['eligible_playtime_records_above_7_calendar_days']) for r in features),
            'independent_qa_passed': True, 'network': dict(network),
            'raw_cached_negative_coverage_qa_passed': True, 'raw_coverage_qa_statistics': raw_qa['statistics'],
            'recorded_attempt_http_statuses': dict(attempt_statuses), 'raw_final_http_statuses': dict(receipt_statuses),
            'new_receipt_attempt_time_min_utc': min(stamps) if stamps else None,
            'new_receipt_attempt_time_max_utc': max(stamps) if stamps else None,
            'all_sentiment_gap_windows_verified': gap.get('windows_checked', 0),
            'all_sentiment_gap_ids_recovered': gap.get('new_negative_ids_recovered', 0),
            'prior_gap_verifications_reused': len(gap.get('prior_verifications_reused', [])),
            'direct_payload_conflicts_not_requeried': len(gap.get('direct_sentiment_conflicts_not_requeried', [])),
            'completion_summary': summary,
            'exports': [{'file': p, 'bytes': (out / p).stat().st_size, 'sha256': digest(out / p)} for p in files],
        }
    manifest = {
        'completed_at_utc': core.now(), 'all_declared_collection_frames_finished': True,
        'all_independent_review_recompute_checks_passed': True,
        'distinct_appids_across_frames': len(all_apps),
        'distinct_app_calendar_window_triples_across_frames': len(all_windows),
        'do_not_sum_frame_rows_as_independent_games': True,
        'frames': result, 'total_new_recorded_network': dict(total_network),
        'cached_initial_200_sources_kept_in_original_paths': True,
        'full_primary_original_first_paid_sales_training_claimed': False,
        'all_missing_values_kept_missing': True,
        'no_unlimited_retries_or_sampling_limit': True,
        'code': [{'file': p.name, 'sha256': digest(p)} for p in sorted(BASE.glob('*.py'))],
    }
    core.atomic_json(BASE / 'collection_delivery_manifest.json', manifest)
    print(json.dumps({
        'all_frames_finished': True, 'distinct_games': len(all_apps), 'distinct_calendar_windows': len(all_windows),
        'frame_games_and_windows': {k: {'games': v['distinct_games'], 'windows': v['windows']} for k, v in result.items()},
        'total_new_recorded_network': dict(total_network),
        'manifest_sha256': digest(BASE / 'collection_delivery_manifest.json'),
    }, indent=2))


if __name__ == '__main__':
    main()
