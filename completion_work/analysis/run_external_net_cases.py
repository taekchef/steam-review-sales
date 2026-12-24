#!/usr/bin/env python3
"""Three source-qualified external net-sales cases, with no pooled gain claim.

Each case receives its own temporally purged model, fitted on historical
third-party conditional estimates. The case targets are not training labels.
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
from interval_model import Preprocess, IntervalGaussian, absolute_error_bounds, paired_error_difference_bounds
from pain_corpus import code_corpus, VERSION
from input_checks import make_window_lookup, verify_table_windows, require_export_ready
from run_interval_research import MODELS, truthcol, json_write

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROTOCOL = 'steam_utc_launch_date_calendar_day1_to_day7_v1'
CASE_IDS = {3829280, 3751730, 1730540}
EXTERNAL_MODELS = {name: MODELS[name] for name in ['baseline', 'plus_playtime', 'plus_pain', 'full']}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument('--targets', type=Path, default=ROOT / 'completion_work/qa/external_net_sales_cases.csv')
    parser.add_argument('--reviews', type=Path, default=ROOT / 'completion_work/reviews/external_net_supplement')
    parser.add_argument('--main-output', type=Path, default=HERE / 'outputs')
    parser.add_argument('--output', type=Path, default=HERE / 'external_net_sales')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    readiness=require_export_ready(args.reviews)
    json_write(args.output/'collector_readiness.json',readiness)
    manifest = json.loads((args.main_output / 'run_manifest.json').read_text())
    if manifest.get('debug_partial') or not manifest.get('full_collection_finished'):
        raise ValueError('External case predictions require the completed historical analysis panel')
    base = pd.read_csv(args.main_output / 'interval_analysis_panel.csv')
    for col in ['launch_date', 'forecast_time', 'label_bracket_available_time']:
        base[col] = pd.to_datetime(base[col], utc=True)
    target = pd.read_csv(args.targets)
    if target.app_id.duplicated().any() or set(target.app_id) != CASE_IDS:
        raise ValueError('External cases differ from the three frozen app IDs')
    history_ids = set(pd.read_csv(args.main_output / 'all_history_joined_field_status.csv', usecols=['app_id']).app_id)
    if CASE_IDS & history_ids:
        raise ValueError('A purported external case is already in the historical source frame')
    # Explicitly exclude every external app from every fitted model, regardless
    # of which case is being evaluated.
    base = base[~base.app_id.isin(CASE_IDS)].copy()
    anchor_columns = [c for c in ['model_launch_anchor_date', 'launch_date_utc', 'steam_public_release_date'] if c in target]
    if not anchor_columns:
        raise ValueError('Source table must provide the declared model launch anchor')
    target['analysis_launch_anchor_date'] = target[anchor_columns].bfill(axis=1).iloc[:, 0]
    target['case_launch_date'] = pd.to_datetime(target.analysis_launch_anchor_date, utc=True)
    target['expected_window_start'] = target.case_launch_date.astype('int64') // 10**9
    target['expected_window_end'] = target.expected_window_start + 604799
    for label in ['target_lower', 'target_upper']:
        target[label] = pd.to_numeric(target[label], errors='raise')
    if not (np.isfinite(target.target_lower) & np.isfinite(target.target_upper) & (target.target_lower >= 0) & (target.target_upper >= target.target_lower)).all():
        raise ValueError('Invalid source-qualified external target bounds')
    counts = pd.read_csv(args.reviews / 'firstweek_counts.csv')
    negatives = pd.read_csv(args.reviews / 'negative_game_features.csv')
    corpus = args.reviews / 'negative_reviews_all_languages.jsonl'
    lookup=make_window_lookup(counts)
    verify_table_windows(negatives,lookup)
    code_corpus(corpus, args.output / 'pain', window_lookup=lookup)
    pain = pd.read_csv(args.output / 'pain/pain_game_features.csv')
    cc = ['app_id', 'window_protocol_id', 'window_start', 'window_end', 'window_query_success', 'window_total_reviews', 'window_total_positive', 'window_total_negative']
    nc = ['app_id', 'negative_retrieval_complete', 'negative_summary_index_consistent', 'trilingual_negative_reviews_not_modified_after_week1', 'eligible_nonempty_pain_texts', 'eligible_pain_text_missing_or_blank', 'eligible_negative_reviews_with_playtime', 'negative_playtime_at_review_median_minutes', 'negative_under_2h_fraction']
    c = counts[cc].rename(columns={col: 'review_' + col for col in cc if col != 'app_id'})
    # Source metadata sometimes already names its expected review protocol.
    if 'review_window_protocol_id' in target:
        target = target.rename(columns={'review_window_protocol_id': 'target_expected_review_protocol_id'})
    data = target.merge(c, on='app_id', how='left', validate='one_to_one').merge(negatives[nc], on='app_id', how='left', validate='one_to_one').merge(pain, on='app_id', how='left', validate='one_to_one')
    data['count_query_success'] = truthcol(data, 'review_window_query_success')
    data['windows_match'] = (data.review_window_protocol_id == PROTOCOL) & (data.review_window_start == data.expected_window_start) & (data.review_window_end == data.expected_window_end)
    if 'window_start' in data:
        data['windows_match'] &= data.window_start.eq(data.expected_window_start) & data.window_end.eq(data.expected_window_end)
    if 'window_protocol_id' in data:
        data['windows_match'] &= data.window_protocol_id.eq(PROTOCOL)
    if 'target_expected_review_protocol_id' in data:
        data['windows_match'] &= data.target_expected_review_protocol_id.eq(PROTOCOL)
    data['count_equation_valid'] = data.review_window_total_reviews == data.review_window_total_positive + data.review_window_total_negative
    data['negative_complete_or_not_applicable'] = (data.review_window_total_negative == 0) | (truthcol(data, 'negative_retrieval_complete') & truthcol(data, 'negative_summary_index_consistent'))
    data['pain_encoding_complete'] = (data.pain_text_n.fillna(0) == data.eligible_nonempty_pain_texts) & (data.pain_stable_eligible_n.fillna(0) == data.trilingual_negative_reviews_not_modified_after_week1)
    data['current_features_complete'] = data.count_query_success & data.windows_match & data.count_equation_valid & data.negative_complete_or_not_applicable & data.pain_encoding_complete
    data['log_reviews'] = np.log1p(data.review_window_total_reviews)
    data['approval'] = data.review_window_total_positive / data.review_window_total_reviews.replace(0, np.nan)
    data['zero_reviews'] = (data.review_window_total_reviews == 0).astype(float)
    data['zero_negative'] = (data.review_window_total_negative == 0).astype(float)
    data['log_median_minutes'] = np.log1p(data.negative_playtime_at_review_median_minutes)
    data['short_share'] = data.negative_under_2h_fraction
    declared_forecast = pd.to_datetime(data.expected_window_end + 1, unit='s', utc=True)
    data['case_forecast_time'] = pd.to_datetime(data.forecast_time_utc, utc=True) if 'forecast_time_utc' in data else declared_forecast
    if not data.case_forecast_time.eq(declared_forecast).all():
        raise ValueError('External source forecast timestamp disagrees with end of declared firstweek')
    data['training_target'] = 'third_party_estimated_day8_to_day60_conditional_sales_interval'
    data['external_target_role'] = 'independent_net_sales_case_point_or_source_qualified_chart_interval'
    data['model_alpha_fixed_before_case_predictions'] = 1.0
    data['not_a_representative_population_sample'] = True
    data.to_csv(args.output / 'external_feature_joined_status.csv', index=False)
    if not data.current_features_complete.all():
        raise ValueError('External feature collection is incomplete or mismatched; see external_feature_joined_status.csv')
    prediction_rows = []
    comparison_rows = []
    case_rows = []
    fitted = []
    for _, case in data.sort_values('case_launch_date').iterrows():
        train = base[(base.launch_date < case.case_forecast_time) & (base.label_bracket_available_time < case.case_forecast_time)].copy()
        if len(train) < 30:
            raise ValueError('Insufficient earlier matured training games for external case ' + str(case.app_id))
        assert not set(train.app_id) & CASE_IDS
        assert train.label_bracket_available_time.max() < case.case_forecast_time
        train[['app_id', 'name', 'launch_date', 'forecast_time', 'label_bracket_available_time']].to_csv(args.output / f'case_{int(case.app_id)}_training_manifest.csv', index=False)
        lower = np.array([float(case.target_lower)])
        upper = np.array([float(case.target_upper)])
        predictions = {}
        common = {'app_id': int(case.app_id), 'name': case['name'], 'launch_anchor_date': case.case_launch_date.isoformat(), 'forecast_time': case.case_forecast_time.isoformat(), 'train_n': len(train), 'max_training_right_bracket': train.label_bracket_available_time.max().isoformat(), 'target_lower': lower[0], 'target_upper': upper[0], 'target_is_point_in_source_table': bool(lower[0] == upper[0]), 'alpha': 1.0, 'training_is_estimated_target_not_actual_net_sales': True, 'actual_live_backtest': False, 'source_status': str(case.source_status), 'source_url': str(case.source_url), 'source_timezone_limit': str(case.source_timezone_limit), 'day_anchor_uncertainty': str(case.day_anchor_uncertainty), 'target_evidence_type': str(case.target_evidence_type), 'exact_transaction_export': str(case.exact_transaction_export).lower() in ['true','1','1.0']}
        case_rows.append({**common, 'firstweek_purchase_reviews': int(case.review_window_total_reviews), 'stable_nonempty_trilingual_negative_texts': int(case.pain_text_n) if pd.notna(case.pain_text_n) else 0, 'negative_median_playtime_minutes': float(case.negative_playtime_at_review_median_minutes) if pd.notna(case.negative_playtime_at_review_median_minutes) else None, 'negative_under_120min_fraction': float(case.negative_under_2h_fraction) if pd.notna(case.negative_under_2h_fraction) else None})
        for name, columns in EXTERNAL_MODELS.items():
            prep = Preprocess(columns).fit(train)
            model = IntervalGaussian(alpha=1.0).fit(prep.transform(train), train.target_lower, train.target_upper)
            point = float(model.predict(prep.transform(pd.DataFrame([case])))[0])
            predictions[name] = point
            error_lo, error_hi = absolute_error_bounds(np.array([point]), lower, upper)
            prediction_rows.append({**common, 'model': name, 'prediction_units': point, 'log_abs_error_lower': float(error_lo[0]), 'log_abs_error_upper': float(error_hi[0]), 'unit_abs_error_lower': float(max(lower[0] - point, point - upper[0], 0)), 'unit_abs_error_upper': float(max(abs(point - lower[0]), abs(point - upper[0]))), 'point_inside_reported_interval': bool(lower[0] <= point <= upper[0]), 'fit_success': bool(model.optimization['success'])})
            fitted.append({'app_id': int(case.app_id), 'model_name': name, 'preprocessor': prep.to_dict(), 'model': model.to_dict()})
        for name in ['plus_playtime', 'plus_pain', 'full']:
            dlo, dhi = paired_error_difference_bounds(np.array([predictions[name]]), np.array([predictions['baseline']]), lower, upper)
            direction = 'not_ordered_over_all_reported_target_values'
            if dhi[0] < 0:
                direction = 'lower_error_over_all_reported_target_values'
            elif dlo[0] > 0:
                direction = 'higher_error_over_all_reported_target_values'
            comparison_rows.append({**common, 'model': name, 'reference': 'baseline', 'log_abs_error_difference_lower': float(dlo[0]), 'log_abs_error_difference_upper': float(dhi[0]), 'direction_within_reported_source_bounds': direction})
    pd.DataFrame(prediction_rows).to_csv(args.output / 'case_predictions.csv', index=False)
    pd.DataFrame(comparison_rows).to_csv(args.output / 'paired_case_error_bounds.csv', index=False)
    pd.DataFrame(case_rows).to_csv(args.output / 'case_summary.csv', index=False)
    json_write(args.output / 'fitted_models.json', fitted)
    inputs = [args.targets, args.reviews / 'firstweek_counts.csv', args.reviews / 'negative_game_features.csv', args.reviews/'final_export_ready.json', corpus, args.main_output / 'interval_analysis_panel.csv', HERE / 'pain_features.py', HERE / 'pain_corpus.py', HERE / 'input_checks.py', HERE / 'interval_model.py', Path(__file__)]
    summary = {'cases': case_rows, 'n_cases': len(case_rows), 'n_point_targets_in_source_table': int((data.target_lower == data.target_upper).sum()), 'n_source_interval_targets': int((data.target_lower != data.target_upper).sum()), 'models': list(EXTERNAL_MODELS), 'alpha': 1.0, 'hyperparameters_not_selected_on_external_cases': True, 'case_ids_absent_from_historical_source_frame': True, 'all_cases_excluded_from_every_fit': True, 'case_specific_right_bracket_purge': True, 'training_target_is_third_party_estimate': True, 'external_evaluation_target_is_disclosed_net_sales_with_source_limits': True, 'aggregate_gain_or_p_value_computed': False, 'retrospective_current_surviving_review_features': True, 'dictionary_version': VERSION, 'source_metadata_retained_in': 'external_feature_joined_status.csv', 'source_sha256': {str(p): sha(p) for p in inputs}, 'execution_environment': {k: os.environ.get(k) for k in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS']}, 'elapsed_seconds': time.perf_counter() - started, 'interpretation_limit': 'Three deliberately selected cross-target/cross-genre/cross-period transfer cases. Source chart/date/timezone uncertainty remains; no representative pooled gain, significance test, feature choice, or claim of three exact targets.'}
    json_write(args.output / 'summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
