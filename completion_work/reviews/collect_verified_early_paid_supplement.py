#!/usr/bin/env python3
"""Collect separately verified earlier paid-access calendar windows.

This is a sensitivity frame. Each app has one independently documented earlier
calendar window; the official-date main frame and all original receipts stay
unchanged. A verified calendar date does not establish an exact launch instant.
"""
import argparse, concurrent.futures, datetime as dt, json, shutil, subprocess, sys
from pathlib import Path
import collect_full_reviews as core

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent.parent
OUT = BASE / 'verified_early_paid_supplement'
SOURCE = ROOT / 'completion_work/targets/ea_playtime_diagnostic/verified_early_paid_review_windows.csv'
PROTOCOL = 'verified_early_paid_calendar_day1_to_day7_v1'
for path in [OUT, OUT / 'raw', OUT / 'game_state']:
    path.mkdir(exist_ok=True)


def prepare():
    queue = OUT / 'fixed_queue.csv'
    if not queue.exists():
        shutil.copyfile(SOURCE, queue)
    rows = core.read_csv(queue)
    assert rows, 'Verified source queue is empty'
    assert len(rows) == len({r['window_id'] for r in rows}) == len({r['app_id'] for r in rows})
    for row in rows:
        assert row['window_protocol_id'] == PROTOCOL
        assert int(row['window_start']) % 86400 == 0
        assert int(row['window_end']) - int(row['window_start']) == 604799
    plan = {
        'prepared_at_utc': core.now(), 'windows': len(rows), 'distinct_games': len(rows),
        'source_path': str(SOURCE.relative_to(ROOT)), 'source_sha256': core.sha(SOURCE),
        'fixed_queue_sha256': core.sha(queue), 'window_protocol_id': PROTOCOL,
        'analysis_frame': 'verified_early_paid_anchor_replacement',
        'main_official_frame_unchanged': True, 'one_replacement_window_per_app': True,
        'calendar_anchor_verified_by_target_audit': True, 'exact_launch_instants_unknown': True,
        'maximum_requests_per_second': 4, 'workers': 8,
    }
    if not (OUT / 'collection_plan.json').exists():
        core.atomic_json(OUT / 'collection_plan.json', plan)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--export-only', action='store_true')
    args = parser.parse_args()
    rows = prepare()
    if not args.execute and not args.export_only:
        print((OUT / 'collection_plan.json').read_text())
        return
    if not json.loads((BASE / 'completion.json').read_text())['queue_finished']:
        raise RuntimeError('Wait for the original main queue before supplementary network work.')
    core.OUT = OUT
    core.RAW = OUT / 'raw'
    core.STATES = OUT / 'game_state'
    core.PROTOCOL = PROTOCOL
    for row in rows:
        for key in ['app_id', 'window_start', 'window_end']:
            row[key] = int(row[key])
        row['launch_ts'] = row['window_start']
        row['canonical_launch_utc_date'] = dt.datetime.fromtimestamp(row['window_start'], dt.timezone.utc).date().isoformat()
        row['canonical_launch_year'] = row['canonical_launch_utc_date'][:4]
        row['canonical_launch_basis'] = 'verified_earlier_paid_access_calendar_date_sensitivity'
        row['official_app_type_code'] = row.get('official_app_type_code', '0')
        row['official_price_status_current'] = 'not_inferred_from_historical_price'
        row['source_conditionally_bracketed_target_available'] = row.get('conditional_target_available', '')
    throttle = core.Throttle(4)
    if not args.export_only:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(core.collect_game, row, throttle) for row in rows]
            for future in concurrent.futures.as_completed(futures):
                future.result()
    counts, features, pages = [], [], []
    returned = stable = 0
    tmp = OUT / 'negative_reviews_all_languages.jsonl.tmp'
    with tmp.open('w', encoding='utf-8') as stream:
        for row in rows:
            path = OUT / 'game_state' / f"{row['window_id']}.json"
            state = core.add_pain_text_availability(json.loads(path.read_text()))
            common = {
                'window_id': row['window_id'],
                'analysis_frame': 'verified_early_paid_anchor_replacement',
                'source_anchor_date_utc': row['canonical_launch_utc_date'],
                'calendar_anchor_verified_by_target_audit': True,
                'launch_timestamp_is_midnight_proxy': True,
                'exact_first_paid_instant_verified': False,
            }
            state['counts'].update(common)
            state['summary'].update(common)
            state['counts'].update({
                'prelaunch_segment_seconds': None, 'returned_sample_prelaunch_flag': None,
                'prelaunch_segment_count': None,
                'prelaunch_segment_check_status': 'exact_launch_instant_unknown_verified_early_paid_calendar_date',
            })
            for review in state['reviews']:
                review.update(common)
                review['created_before_exact_launch'] = None
                stream.write(json.dumps(review, ensure_ascii=False) + '\n')
                returned += 1
                stable += review['eligible_trilingual_unmodified']
            for page in state['pages']:
                page.update({'window_id': row['window_id'], 'window_start': row['window_start'],
                             'window_end': row['window_end'], 'window_protocol_id': PROTOCOL})
            core.atomic_json(path, state)
            counts.append(state['counts'])
            features.append(state['summary'])
            pages.extend(state['pages'])
    tmp.replace(OUT / 'negative_reviews_all_languages.jsonl')
    core.atomic_csv(OUT / 'firstweek_counts.csv', counts)
    core.atomic_csv(OUT / 'negative_game_features.csv', features)
    core.atomic_csv(OUT / 'pagination_receipts.csv', pages)
    summary = {
        'completed_at_utc': core.now(), 'queue_finished': True,
        'windows': len(rows), 'distinct_games': len(rows),
        'successful_count_windows': sum(c['window_query_success'] is True for c in counts),
        'explicit_zero_windows': sum(c['window_query_success'] is True and c['window_total_reviews'] == 0 for c in counts),
        'negative_records': returned, 'stable_trilingual_records': stable,
        'complete_negative_windows': sum(f['negative_retrieval_complete'] is True for f in features),
        'partial_negative_windows': sum(f['negative_retrieval_complete'] is False for f in features),
        'playtime_available_windows': sum(f['negative_playtime_at_review_median_minutes'] is not None for f in features),
        'eligible_nonempty_pain_texts': sum(f['eligible_nonempty_pain_texts'] for f in features),
        'eligible_pain_text_missing_or_blank': sum(f['eligible_pain_text_missing_or_blank'] for f in features),
        'eligible_playtime_records_above_7_calendar_days': sum(f['eligible_playtime_records_above_7_calendar_days'] for f in features),
        'merge_key': ['app_id', 'window_start', 'window_end'],
        'main_official_frame_unchanged': True, 'strict_original_training_ready': False,
        **throttle.summary(),
    }
    core.atomic_json(OUT / 'completion.json', summary)
    print(json.dumps(summary, indent=2))
    if args.execute and not args.export_only:
        core.atomic_json(OUT / 'initial_network_execution_stats.json', throttle.summary())
        subprocess.run([sys.executable, str(BASE / 'verify_index_gaps.py'), '--execute',
                        '--directory', 'verified_early_paid_supplement'], cwd=ROOT, check=True)
        subprocess.run([sys.executable, str(__file__), '--export-only'], cwd=ROOT, check=True)
        core.atomic_json(OUT / 'final_export_ready.json', {
            'ready_at_utc': core.now(), 'full_frame_export_complete': True,
            'bounded_gap_verification_complete': True,
            'independent_qa_file': 'independent_recompute_qa.json',
        })


if __name__ == '__main__':
    main()
