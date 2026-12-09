#!/usr/bin/env python3
"""Replace late metadata windows with separately verified continuous paid access.

The official-date main experiment stays unchanged. Confirmed late anchors are
removed from this scenario even when their earlier target cannot be recovered.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import numpy as np
import pandas as pd
from input_checks import make_window_lookup, verify_table_windows, assert_matching_window, require_export_ready
from pain_corpus import nonempty_text
from pain_features import code_text, VERSION, truth
from run_interval_research import fit_experiment, truthcol, json_write

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROTOCOL = 'verified_early_paid_calendar_day1_to_day7_v1'
SCENARIO = 'verified_early_paid_anchor_replacement'


def main():
    started = time.perf_counter()
    p = argparse.ArgumentParser()
    p.add_argument('--audit', type=Path, default=ROOT / 'completion_work/targets/ea_playtime_diagnostic/all33_anchor_dispositions.csv')
    p.add_argument('--targets', type=Path, default=ROOT / 'completion_work/targets/ea_playtime_diagnostic/verified_early_paid_replacement_targets.csv')
    p.add_argument('--reviews', type=Path, default=ROOT / 'completion_work/reviews/verified_early_paid_supplement')
    p.add_argument('--main-output', type=Path, default=HERE / 'outputs')
    a = p.parse_args()
    out = a.main_output / 'early_paid_replacement_inputs'
    out.mkdir(parents=True, exist_ok=True)
    readiness=require_export_ready(a.reviews)
    json_write(out/'collector_readiness.json',readiness)
    manifest_path = a.main_output / 'run_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('debug_partial') or not manifest.get('full_collection_finished'):
        raise ValueError('Earlier-paid replacement requires the completed main historical analysis')
    base = pd.read_csv(a.main_output / 'interval_analysis_panel.csv')
    for col in ['launch_date', 'forecast_time', 'label_bracket_available_time']:
        base[col] = pd.to_datetime(base[col], utc=True)
    cuts = json.loads((a.main_output / 'frozen_calendar_cuts.json').read_text())
    test_cut = pd.Timestamp(cuts['test_cut'])
    val_cut = pd.Timestamp(cuts['validation_cut'])
    audit = pd.read_csv(a.audit)
    if audit.app_id.duplicated().any():
        raise ValueError('The bounded source audit must have one row per app ID')
    remove_ids = set(audit.loc[truthcol(audit, 'verified_reanchor_required'), 'app_id'])
    target = pd.read_csv(a.targets)
    if target.app_id.duplicated().any() or target.window_id.duplicated().any():
        raise ValueError('A replacement scenario must have one declared window per app ID')
    if set(target.app_id) - remove_ids:
        raise ValueError('A new target lacks a source-qualified reanchor disposition')
    counts = pd.read_csv(a.reviews / 'firstweek_counts.csv')
    ng = pd.read_csv(a.reviews / 'negative_game_features.csv')
    lookup = make_window_lookup(counts, keys=('window_id', 'app_id'))
    verify_table_windows(ng, lookup, keys=('window_id', 'app_id'))
    grouped = {}
    corpus = a.reviews / 'negative_reviews_all_languages.jsonl'
    raw_n = 0
    with corpus.open() as f, (out / 'pain_window_review_labels.jsonl').open('w') as encoded:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            raw_n += 1
            assert_matching_window(r, lookup, keys=('window_id', 'app_id'))
            if not truth(r.get('eligible_trilingual_unmodified')):
                continue
            key = (str(r['window_id']), int(r['app_id']), int(r['window_start']), int(r['window_end']))
            st = grouped.setdefault(key, {'window_id': key[0], 'app_id': key[1], 'window_start': key[2], 'window_end': key[3], 'pain_stable_eligible_n': 0, 'pain_missing_blank_n': 0, 'pain_text_n': 0, 'pain_tech_n': 0, 'pain_content_n': 0})
            st['pain_stable_eligible_n'] += 1
            text = r.get('review_text')
            if not nonempty_text(text):
                st['pain_missing_blank_n'] += 1
                continue
            labels = code_text(text)
            st['pain_text_n'] += 1
            st['pain_tech_n'] += int(labels['tech_label'])
            st['pain_content_n'] += int(labels['content_label'])
            encoded.write(json.dumps({'window_id': key[0], 'app_id': key[1], 'recommendationid': str(r['recommendationid']), 'text_sha256': hashlib.sha256(text.encode()).hexdigest(), 'dictionary_version': VERSION, **labels}, ensure_ascii=False) + '\n')
    fields = ['window_id', 'app_id', 'window_start', 'window_end', 'pain_stable_eligible_n', 'pain_missing_blank_n', 'pain_text_n', 'pain_tech_n', 'pain_content_n']
    pain = pd.DataFrame(list(grouped.values()), columns=fields)
    pain['pain_tech_share'] = pain.pain_tech_n / pain.pain_text_n.replace(0, np.nan)
    pain['pain_content_share'] = pain.pain_content_n / pain.pain_text_n.replace(0, np.nan)
    pain.to_csv(out / 'pain_window_features.csv', index=False)
    if 'review_window_protocol_id' in target:
        target = target.rename(columns={'review_window_protocol_id': 'target_expected_review_protocol_id'})
    cc = ['window_id', 'app_id', 'window_protocol_id', 'window_start', 'window_end', 'window_query_success', 'window_total_reviews', 'window_total_positive', 'window_total_negative']
    nc = ['window_id', 'app_id', 'negative_retrieval_complete', 'negative_summary_index_consistent', 'trilingual_negative_reviews_not_modified_after_week1', 'eligible_nonempty_pain_texts', 'eligible_pain_text_missing_or_blank', 'eligible_negative_reviews_with_playtime', 'negative_playtime_at_review_median_minutes', 'negative_under_2h_fraction', 'eligible_playtime_records_above_7_calendar_days']
    c = counts[cc].rename(columns={col: 'review_' + col for col in cc if col not in ['window_id', 'app_id']})
    d = target.merge(c, on=['window_id', 'app_id'], how='left', validate='one_to_one').merge(ng[nc], on=['window_id', 'app_id'], how='left', validate='one_to_one').merge(pain, on=['window_id', 'app_id', 'window_start', 'window_end'], how='left', validate='one_to_one')
    d['count_query_success'] = truthcol(d, 'review_window_query_success')
    d['windows_match'] = d.window_protocol_id.eq(PROTOCOL) & d.review_window_protocol_id.eq(PROTOCOL) & d.window_start.eq(d.review_window_start) & d.window_end.eq(d.review_window_end)
    if 'target_expected_review_protocol_id' in d:
        d['windows_match'] &= d.target_expected_review_protocol_id.eq(PROTOCOL)
    d['count_equation_valid'] = d.review_window_total_reviews == d.review_window_total_positive + d.review_window_total_negative
    d['negative_complete_or_not_applicable'] = (d.review_window_total_negative == 0) | (truthcol(d, 'negative_retrieval_complete') & truthcol(d, 'negative_summary_index_consistent'))
    d['pain_encoding_complete'] = (d.pain_text_n.fillna(0) == d.eligible_nonempty_pain_texts) & (d.pain_stable_eligible_n.fillna(0) == d.trilingual_negative_reviews_not_modified_after_week1)
    if not d.loc[d.count_query_success, 'pain_encoding_complete'].all():
        raise ValueError('Earlier-paid corpus does not reproduce independent summary counts')
    anchors = [col for col in ['continuous_paid_anchor_date', 'scenario_anchor_date', 'launch_date_utc', 'anchor_date_utc'] if col in d]
    if not anchors:
        raise ValueError('Replacement target lacks its declared continuous-access anchor')
    d['launch_date'] = pd.to_datetime(d[anchors].bfill(axis=1).iloc[:, 0], utc=True)
    d['forecast_time'] = pd.to_datetime(d.window_end + 1, unit='s', utc=True)
    if 'forecast_time_utc' in d:
        if not d.forecast_time.eq(pd.to_datetime(d.forecast_time_utc, utc=True)).all():
            raise ValueError('Declared replacement forecast timestamp is inconsistent')
    d['label_bracket_available_time'] = pd.to_datetime(d.label_bracket_available_time, utc=True)
    d['early_paid_replacement_eligible'] = truthcol(d, 'early_paid_sensitivity_candidate') & truthcol(d, 'continuous_public_paid_access') & truthcol(d, 'conditional_target_available') & d.windows_match & d.count_query_success & d.count_equation_valid & d.negative_complete_or_not_applicable & d.pain_encoding_complete & d.label_bracket_available_time.notna() & (d.launch_date >= pd.Timestamp('2013-11-25', tz='UTC'))
    d['log_reviews'] = np.log1p(d.review_window_total_reviews)
    d['approval'] = d.review_window_total_positive / d.review_window_total_reviews.replace(0, np.nan)
    d['zero_reviews'] = (d.review_window_total_reviews == 0).astype(float)
    d['zero_negative'] = (d.review_window_total_negative == 0).astype(float)
    d['log_median_minutes'] = np.log1p(d.negative_playtime_at_review_median_minutes)
    d['short_share'] = d.negative_under_2h_fraction
    d.loc[d.negative_complete_or_not_applicable & d.pain_text_n.isna(), 'pain_text_n'] = 0
    d['source_actually_available_then'] = False
    d['original_exact_sales_experiment_ready'] = False
    d['anchor_source_in_combined_sensitivity'] = 'verified_continuous_public_paid_access'
    d.to_csv(out / 'earlier_paid_window_joined_status.csv', index=False)
    extra = d[d.early_paid_replacement_eligible].copy()
    original_ids = set(base.app_id)
    new_ids = set(extra.app_id)
    main_removed = original_ids & remove_ids
    unchanged = base[~base.app_id.isin(remove_ids)].copy()
    unchanged['anchor_source_in_combined_sensitivity'] = 'official_utc_main_unchanged'
    combined = pd.concat([unchanged, extra], ignore_index=True)
    if combined.app_id.duplicated().any():
        raise ValueError('Old/new duplicate app ID in the replacement scenario')
    combined.to_csv(out / 'replacement_analysis_panel.csv', index=False)
    audit['was_in_official_main'] = audit.app_id.isin(original_ids)
    audit['old_main_row_removed'] = audit.app_id.isin(main_removed)
    audit['usable_continuous_paid_window_added'] = audit.app_id.isin(new_ids)
    audit['removed_without_usable_replacement'] = audit.app_id.isin(main_removed - new_ids)
    audit.to_csv(out / 'all_bounded_audit_replacement_dispositions.csv', index=False)
    result = fit_experiment(combined, SCENARIO, a.main_output / SCENARIO, test_cut, val_cut)
    scope = {'bounded_source_audit_games': len(audit), 'source_verified_reanchor_required_games': len(remove_ids), 'source_reanchor_target_rows':len(target), 'official_main_games_unchanged_in_primary_results': len(base), 'old_official_main_rows_removed': len(main_removed), 'original_main_games_with_new_usable_window': len(original_ids & new_ids), 'newly_analyzable_games_after_reanchor': len(new_ids - original_ids), 'removed_without_usable_replacement': len(main_removed - new_ids), 'usable_continuous_paid_windows': len(extra), 'old_and_new_windows_never_coexist_for_one_app': True, 'global_earliest_paid_exposure_not_claimed': True, 'earlier_limited_beta_backer_contact_retained_as_scope_limit': True, 'main_calendar_cuts_unchanged': True, 'never_combined_with_provider_augmentation': True}
    result.update(scope)
    json_write(a.main_output / SCENARIO / 'experiment_summary.json', result)
    summaries = json.loads((a.main_output / 'all_experiment_summaries.json').read_text())
    summaries = [r for r in summaries if r['scenario'] != SCENARIO] + [result]
    json_write(a.main_output / 'all_experiment_summaries.json', summaries)
    inputs = [a.audit, a.targets, a.reviews / 'firstweek_counts.csv', a.reviews / 'negative_game_features.csv', a.reviews/'final_export_ready.json', corpus, HERE / 'pain_features.py', HERE / 'input_checks.py', Path(__file__)]
    scope.update({'raw_review_records': raw_n, 'source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}, 'execution_environment': {k: os.environ.get(k) for k in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS']}, 'elapsed_seconds': time.perf_counter() - started})
    json_write(out / 'replacement_summary.json', scope)
    manifest['experiments'] = summaries
    manifest['earlier_paid_replacement'] = scope
    json_write(manifest_path, manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
