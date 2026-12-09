#!/usr/bin/env python3
"""Build final typed, analysis-ready exports from immutable per-game receipts.

No network access. This does not create sales labels or pain-point annotations.
Requires the entire declared original+supplementary review queue to be complete.
"""
import collections,csv,datetime as dt,hashlib,json,os,sys
from pathlib import Path
import collect_full_reviews as core

OUT=Path(__file__).resolve().parent;ROOT=OUT.parent.parent
REVIEW_BETA_DATE='2013-11-25'

def remaining_discrepancy(state):
    c=state['counts'];f=state['summary'];appid=int(c['app_id']);expected=f.get('negative_index_count_during_fetch')
    reasons=[];verification=state.get('all_sentiment_gap_verification');prior_path=None;prior=None
    prior_candidate=ROOT/'fullscale_work/launch/negative_features_v1'/f'fallback_all_reviews_{appid}.json'
    if not verification and prior_candidate.exists():
        prior=json.loads(prior_candidate.read_text())
        if prior.get('negative_filter_initial_index')==expected and prior.get('all_review_index')==c.get('window_total_reviews'):
            prior_path=prior_candidate
        else:prior=None
    if c['window_query_success'] is not True:reasons.append('unresolved_summary')
    if any(p.get('http_status')!=200 for p in state['pages']):reasons.append('retained_current_http_or_transport_failure')
    explicit_positive=sum(r['voted_up'] is True for r in state['reviews'])
    unknown_sentiment=sum(not isinstance(r['voted_up'],bool) for r in state['reviews'])
    if explicit_positive:reasons.append('negative_filter_returned_currently_positive_payload')
    if unknown_sentiment:reasons.append('negative_filter_returned_unknown_sentiment_payload')
    if f['not_explicit_steam_purchase_reviews']:reasons.append('not_explicit_steam_purchase_payload')
    if f['out_of_window_reviews']:reasons.append('out_of_window_payload')
    if f['missing_recommendation_ids']:reasons.append('returned_record_missing_identifier')
    if f['duplicate_payload_conflicts']:reasons.append('conflicting_duplicate_payload')
    if f.get('index_count_stable_across_pages') is False:reasons.append('negative_index_changed_across_pages')
    if f.get('negative_summary_index_consistent') is False and c['window_query_success']:reasons.append('summary_vs_negative_page_index_difference')
    if verification and any(p.get('all_fetched_pages_transport_and_structure_valid') is False for p in verification.get('partitions',[])):
        reasons.append('alternative_page_http_or_review_structure_invalid')
    if verification and any(p.get('all_page_indices_explicit_stable_match_first_total') is False for p in verification.get('partitions',[])):
        reasons.append('alternative_page_index_missing_changed_or_mismatched')
    if expected is not None and expected>f['negative_reviews_retrieved_unique']:
        reasons.append('negative_index_exceeds_retrieved_unique_ids_after_bounded_alternative_check' if verification or prior else 'negative_index_exceeds_retrieved_unique_ids')
    elif expected is not None and expected<f['negative_reviews_retrieved_unique']:reasons.append('returned_unique_ids_exceed_negative_index')
    pages=[p for p in state['pages'] if p.get('page_kind')=='all_gap_verification']
    if verification:
        method='one_bounded_all_sentiment_pagination_attempt';n=verification['page_count'];stop=verification['stop_reason']
        all_index=verification['all_sentiment_index'];all_returned=verification['all_sentiment_unique_returned'];all_neg=verification['all_sentiment_valid_negatives'];recovered=len(verification['new_negative_ids_recovered'])
    elif prior:
        method='reused_frozen_prior_all_sentiment_pagination';n=len(prior['pages']);stop=prior['stop']
        all_index=prior['all_review_index'];all_returned=prior['all_reviews_returned'];all_neg=prior['explicit_negative_returned'];recovered=len(prior['additional_negative_ids'])
    else:
        method='direct_payload_evidence_no_duplicate_bulk_query';n=0;stop=None;all_index=all_returned=all_neg=None;recovered=0
    return {'app_id':appid,'name':c.get('name') or f.get('name'),'window_start':c['window_start'],'window_end':c['window_end'],'window_protocol_id':c['window_protocol_id'],
            'reason_codes':'|'.join(reasons) or 'other_explicit_completeness_failure','initial_negative_index':c.get('window_total_negative'),
            'negative_page_index':expected,'returned_unique_ids':f['negative_reviews_retrieved_unique'],'valid_current_negative_ids':f['negative_reviews_valid_window_purchase_sentiment'],
            'negative_index_shortfall_unique_ids':expected-f['negative_reviews_retrieved_unique'] if expected is not None else None,
            'not_explicit_negative_payloads':f['not_explicit_negative_reviews'],'currently_explicit_positive_payloads':explicit_positive,
            'unknown_sentiment_payloads':unknown_sentiment,'negative_pagination_stop_reason':f['pagination_stop_reason'],
            'negative_filter_page_receipts':sum(p.get('page_kind')=='negative' for p in state['pages']),
            'bounded_verification_method':method,'all_sentiment_verification_pages':n,'all_sentiment_verification_stop_reason':stop,
            'verification_partition_count':verification.get('retrieval_partition_count',1) if verification else (1 if prior else 0),
            'verification_partition_seconds':verification.get('retrieval_partition_seconds') if verification else None,
            'partition_index_sum_matches_original_whole_index':verification.get('partition_index_sum_matches_whole_window') if verification else None,
            'incomplete_verification_partitions':sum(p['complete'] is False for p in verification.get('partitions',[])) if verification else None,
            'negative_coverage_unverified_partitions':sum(p.get('negative_coverage_verified') is False for p in verification.get('partitions',[])) if verification else None,
            'full_positive_pagination_skipped_partitions':verification.get('full_positive_pagination_skipped_partitions',0) if verification else 0,
            'all_three_partition_indices_match_original_whole':verification.get('all_three_partition_indices_match_original_whole') if verification else None,
            'alternative_response_invalid_partitions':sum(p.get('all_fetched_pages_transport_and_structure_valid') is False for p in verification.get('partitions',[])) if verification else None,
            'alternative_index_invalid_partitions':sum(p.get('all_page_indices_explicit_stable_match_first_total') is False for p in verification.get('partitions',[])) if verification else None,
            'cross_partition_duplicate_ids':len(verification.get('cross_partition_duplicate_ids',[])) if verification else None,
            'all_sentiment_terminal_http_status':pages[-1].get('http_status') if pages else None,
            'all_sentiment_index':all_index,'all_sentiment_returned_unique_ids':all_returned,'all_sentiment_valid_negative_ids':all_neg,'additional_negative_ids_recovered':recovered,
            'reused_prior_verification_file':str(prior_path.relative_to(ROOT)) if prior_path else None,
            'reused_prior_verification_sha256':core.sha(prior_path) if prior_path else None,'remaining_missing_ids_not_fabricated':True}

def main():
    qpath=OUT/'final_queue.csv' if (OUT/'final_queue.csv').exists() else OUT/'fixed_queue.csv'
    queue=core.read_csv(qpath);q={int(r['app_id']):r for r in queue}
    counts=[];features=[];pages=[];discrepancies=[];gap_results=[];classes=collections.Counter();language_counts=collections.Counter();review_counts=collections.Counter();byyear={}
    tmp=OUT/'negative_reviews_all_languages.jsonl.tmp'
    with tmp.open('w',encoding='utf-8') as stream:
        for appid in sorted(q):
            path=OUT/'game_state'/f'{appid}.json'
            if not path.exists():raise RuntimeError(f'Queue incomplete: missing state {appid}')
            state=core.add_pain_text_availability(json.loads(path.read_text()));c=dict(state['counts']);f=dict(state['summary']);r=q[appid]
            for key in ['name','canonical_launch_basis','canonical_launch_utc_date','canonical_launch_year','official_app_type_code','official_price_status_current']:
                c[key]=r.get(key)
            c['canonical_launch_predates_reviews_beta']=c['canonical_launch_utc_date']<REVIEW_BETA_DATE
            c['pre_review_beta_interpretation']='Predates the Steam Reviews public beta; launch-week review coverage is not directly comparable, and a retrospective zero is not proof of no contemporary customer feedback' if c['canonical_launch_predates_reviews_beta'] else None
            c['firstweek_review_availability_status']=('missing_query_failed' if c['window_query_success'] is not True else ('explicit_zero_before_review_system' if c['canonical_launch_predates_reviews_beta'] and c['window_total_reviews']==0 else ('explicit_zero' if c['window_total_reviews']==0 else 'positive_observed')))
            c['supplemental_ea_hold_correction']=str(r.get('planned_ea_exit_false_positive_corrected')).lower()=='true'
            c['negative_body_index_verified']=f['negative_retrieval_complete'] is True or c.get('window_total_negative')==0
            c['negative_body_discrepancy_detected']=f['negative_retrieval_complete'] is False and (c.get('window_total_negative') or 0)>0
            c['window_total_negative']=c.get('window_total_negative')
            if c.get('window_query_success'):
                c['approval_rate']=c['window_total_positive']/c['window_total_reviews'] if c['window_total_reviews'] else None
            else:c['approval_rate']=None
            counts.append(c);features.append(f);pages.extend(state['pages'])
            if state.get('all_sentiment_gap_verification'):gap_results.append(state['all_sentiment_gap_verification'])
            if f['negative_retrieval_complete'] is False:discrepancies.append(remaining_discrepancy(state))
            if not c['window_query_success']:classification='missing_firstweek_counts'
            elif c['window_total_reviews']==0:classification='explicit_zero_firstweek_reviews'
            elif c['window_total_negative']==0:classification='positive_reviews_but_no_negatives'
            elif f['negative_retrieval_complete'] is False:classification='negative_retrieval_partial'
            elif f['trilingual_negative_reviews_not_modified_after_week1']==0:classification='complete_negative_retrieval_but_no_stable_trilingual_text'
            elif f['eligible_nonempty_pain_texts']==0 and f['eligible_negative_reviews_with_playtime']>0:classification='playtime_available_but_all_eligible_text_blank'
            elif f['eligible_nonempty_pain_texts']==0:classification='stable_rows_but_no_nonempty_text_or_playtime'
            elif f['eligible_negative_reviews_with_playtime']==0:classification='eligible_negative_text_but_no_playtime'
            else:classification='complete_negative_retrieval_with_stable_text_and_playtime'
            classes[classification]+=1
            yr=c['canonical_launch_year'];byyear.setdefault(yr,collections.Counter());y=byyear[yr]
            y['games']+=1;y['summary_success']+=int(c['window_query_success'] is True);y['explicit_zero']+=int(c['window_query_success'] is True and c['window_total_reviews']==0)
            y['approval_available']+=int(c['approval_rate'] is not None);y['with_negative_reviews']+=int((c['window_total_negative'] or 0)>0)
            y['negative_retrieval_complete']+=int(f['negative_retrieval_complete'] is True);y['playtime_available']+=int(f['negative_playtime_at_review_median_minutes'] is not None)
            for review in state['reviews']:
                stream.write(json.dumps(review,ensure_ascii=False)+'\n');language_counts[review['language']]+=1
                review_counts['returned_records']+=1;review_counts['valid_current_negative_window_purchase']+=int(review['in_requested_created_window'] and review['is_negative_explicit'] and review['is_steam_purchase_explicit'])
                review_counts['stable_trilingual_text']+=int(review['eligible_trilingual_unmodified']);review_counts['stable_trilingual_with_playtime']+=int(review['eligible_trilingual_unmodified_with_playtime'])
                review_counts['eligible_nonempty_pain_texts']+=int(review['eligible_nonempty_pain_text'])
                review_counts['eligible_pain_text_missing_or_blank']+=int(review['eligible_trilingual_unmodified'] and not review['review_text_nonempty'])
                review_counts['eligible_playtime_records_above_7_calendar_days']+=int(review['eligible_trilingual_unmodified_with_playtime'] and review['playtime_at_review_above_7_calendar_days'])
                review_counts['playtime_missing_in_eligible_text']+=int(review['eligible_trilingual_unmodified'] and review['playtime_at_review_missing'])
                review_counts['modified_after_window_or_invalid_updated_time']+=int(not review['not_modified_after_week1_end'])
    tmp.replace(OUT/'negative_reviews_all_languages.jsonl')
    core.atomic_csv(OUT/'firstweek_counts.csv',counts);core.atomic_csv(OUT/'negative_game_features.csv',features)
    core.atomic_csv(OUT/'pagination_receipts.csv',pages)
    core.atomic_csv(OUT/'coverage_by_launch_year.csv',[{'launch_year':y,**dict(v)} for y,v in sorted(byyear.items())])
    core.atomic_csv(OUT/'mutually_exclusive_game_status.csv',[{'status':k,'games':v,'share_of_query_frame':v/len(q)} for k,v in classes.items()])
    core.atomic_json(OUT/'remaining_negative_discrepancies.json',discrepancies)
    if discrepancies:core.atomic_csv(OUT/'remaining_negative_discrepancies.csv',discrepancies)
    else:(OUT/'remaining_negative_discrepancies.csv').write_text('app_id,reason_codes\n')
    rawpaths=sorted((OUT/'raw').glob('*.json'));rawstatus=collections.Counter();attempt_statuses=collections.Counter();attempt_errors=collections.Counter();attempts=0
    optimization_path=OUT/'run_history/cached_negative_coverage_optimization'
    pause=json.loads((optimization_path/'before_stop.json').read_text()) if (optimization_path/'before_stop.json').exists() else {}
    resume=json.loads((optimization_path/'resume_record.json').read_text()) if (optimization_path/'resume_record.json').exists() else {}
    optimization_timing=collections.Counter()
    for path in rawpaths:
        receipt=json.loads(path.read_text());attempts+=len(receipt.get('attempts',[]));rawstatus[str(receipt.get('http_status'))]+=1
        stamp=receipt.get('fetched_at_utc','')
        if resume.get('resumed_at_utc') and stamp>=resume['resumed_at_utc']:
            optimization_timing['saved_raw_receipts_fetched_at_or_after_optimization_resume']+=1
            optimization_timing['recorded_network_attempts_in_these_receipts']+=len(receipt.get('attempts',[]))
        elif pause.get('at_utc') and stamp>=pause['at_utc']:
            optimization_timing['saved_raw_receipts_fetched_between_pause_snapshot_and_resume']+=1
        for attempt in receipt.get('attempts',[]):
            if attempt.get('http_status') is not None:attempt_statuses[str(attempt['http_status'])]+=1
            elif attempt.get('error'):attempt_errors[attempt['error'].split(':',1)[0]]+=1
    gap_pages=[p for p in pages if p.get('page_kind')=='all_gap_verification']
    parts=[p for v in gap_results for p in v.get('partitions',[])]
    initial_optimization=json.loads((OUT/'gap_verification_execution_optimization.json').read_text()) if (OUT/'gap_verification_execution_optimization.json').exists() else {}
    full_page_lower_bound=sum(max(1,(p['first_summary']['total']+99)//100) for p in parts if p['first_summary']['valid'])
    execution_audit={'created_at_utc':core.now(),'fixed_gap_games':len({v['app_id'] for v in gap_results}),
        'actual_retrieval_partitions':len(parts),'actual_proof_page_references':len(gap_pages),
        'actual_distinct_proof_receipts':len({p['receipt_file'] for p in gap_pages}),
        'index_based_full_pagination_lower_bound_before_partition_rounding':initial_optimization.get('index_based_minimum_pages_before_partition_rounding'),
        'index_based_full_pagination_lower_bound_for_observed_partition_indices':full_page_lower_bound,
        'partition_index_lower_bound_is_not_measured_counterfactual_request_total':True,
        'primary_raw_receipts_at_optimization_pause_snapshot':pause.get('raw_receipts_before_stop'),
        'primary_raw_receipts_at_final_export':len(rawpaths),
        'additional_saved_primary_receipts_after_pause_snapshot':len(rawpaths)-pause['raw_receipts_before_stop'] if pause.get('raw_receipts_before_stop') is not None else None,
        'original_full_pagination_game_results_reused':sum(v.get('verification_method') is None for v in gap_results),
        'optimized_game_results':sum(v.get('verification_method')=='cached_negative_ids_plus_segment_indices_then_targeted_all_sentiment' for v in gap_results),
        'positive_pagination_skipped_partitions':sum(p.get('full_positive_pagination_skipped') is True for p in parts),
        'strict_negative_coverage_verified_partitions':sum(p.get('negative_coverage_verified') is True for p in parts),
        'new_negative_ids_recovered':sum(len(v['new_negative_ids_recovered']) for v in gap_results),
        'finite_scope_not_expanded':True,'no_full_positive_corpus_claim_from_negative_coverage':True,
        'uncommitted_interrupted_requests_not_in_recorded_request_counts':True,
        'independent_raw_proof_audit':'gap_raw_coverage_qa.json','per_partition_raw_proofs':'gap_raw_coverage_qa_by_partition.csv',
        'pause_snapshot':pause,'resume_record':resume,**dict(optimization_timing)}
    core.atomic_json(OUT/'gap_verification_execution_result.json',execution_audit)
    sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
    import pandas as pd
    import pyarrow as pa
    import pyarrow.json as paj
    import pyarrow.parquet as pq
    for basename in ['firstweek_counts','negative_game_features','pagination_receipts','coverage_by_launch_year']:
        frame=pd.read_csv(OUT/f'{basename}.csv',encoding='utf-8-sig',low_memory=False,keep_default_na=False,na_values=[''],dtype={'app_id':'Int64','name':'string'})
        frame.to_parquet(OUT/f'{basename}.parquet',index=False,compression='zstd')
    # Explicit nullable types avoid making a globally valid field null-only just
    # because the first streaming block happens to contain only missing values.
    review_schema=pa.schema(
        [(k,pa.int64()) for k in ['app_id','timestamp_created','timestamp_updated','author_playtime_at_review_minutes','window_start','window_end','first_seen_page']]+
        [(k,pa.string()) for k in ['recommendationid','language','review_text','window_protocol_id','fetched_at_utc','receipt_file']]+
        [(k,pa.bool_()) for k in ['voted_up','steam_purchase','received_for_free','written_during_early_access','in_requested_created_window',
          'is_negative_explicit','is_steam_purchase_explicit','analysis_language','not_modified_after_week1_end','created_before_exact_launch',
          'playtime_at_review_missing','eligible_trilingual_unmodified','eligible_trilingual_unmodified_with_playtime','duplicate_payload_conflict',
          'pain_point_features_computed','training_ready','review_text_nonempty','eligible_nonempty_pain_text','playtime_at_review_above_7_calendar_days']])
    with paj.open_json(OUT/'negative_reviews_all_languages.jsonl',read_options=paj.ReadOptions(block_size=16*1024*1024),
                       parse_options=paj.ParseOptions(explicit_schema=review_schema,unexpected_field_behavior='error')) as reader:
        writer=None
        try:
            for batch in reader:
                if writer is None:writer=pq.ParquetWriter(OUT/'negative_reviews_all_languages.parquet',batch.schema,compression='zstd')
                writer.write_batch(batch)
        finally:
            if writer is not None:writer.close()
    outfiles=['firstweek_counts.csv','firstweek_counts.parquet','negative_game_features.csv','negative_game_features.parquet',
              'negative_reviews_all_languages.jsonl','negative_reviews_all_languages.parquet','pagination_receipts.csv','pagination_receipts.parquet',
              'coverage_by_launch_year.csv','coverage_by_launch_year.parquet','mutually_exclusive_game_status.csv',
              'remaining_negative_discrepancies.csv','remaining_negative_discrepancies.json','gap_verification_execution_result.json']
    summary={'finalized_at_utc':core.now(),'queue_file':qpath.name,'games':len(q),'distinct_appids':len({c['app_id'] for c in counts}),
             'firstweek_summary_success':sum(c['window_query_success'] is True for c in counts),
             'firstweek_summary_missing':sum(c['window_query_success'] is not True for c in counts),
             'approval_available_games':sum(c['approval_rate'] is not None for c in counts),
             'explicit_zero_firstweek_games':sum(c['window_query_success'] is True and c['window_total_reviews']==0 for c in counts),
             'pre_steam_review_beta_launch_games':sum(c['canonical_launch_predates_reviews_beta'] for c in counts),
             'with_negative_reviews':sum((c['window_total_negative'] or 0)>0 for c in counts),
             'no_negative_reviews':sum(c['window_query_success'] is True and c['window_total_negative']==0 for c in counts),
             'negative_retrieval_complete_games':sum(f['negative_retrieval_complete'] is True for f in features),
             'negative_retrieval_partial_games':sum(f['negative_retrieval_complete'] is False and (f['negative_index_count_from_summary'] or 0)>0 for f in features),
             'playtime_available_games':sum(f['negative_playtime_at_review_median_minutes'] is not None for f in features),
             'nonempty_pain_text_available_games':sum(f['eligible_nonempty_pain_texts']>0 for f in features),
             'complete_nonempty_pain_text_available_games':sum(f['eligible_nonempty_pain_texts']>0 and f['negative_retrieval_complete'] is True for f in features),
             'complete_playtime_available_games':sum(f['negative_playtime_at_review_median_minutes'] is not None and f['negative_retrieval_complete'] is True for f in features),
             'games_with_eligible_playtime_above_7_calendar_days':sum(f['eligible_playtime_records_above_7_calendar_days']>0 for f in features),
             'high_playtime_rule_is_diagnostic_not_a_filter':True,
             'remaining_negative_discrepancy_reasons':dict(collections.Counter(r['reason_codes'] for r in discrepancies)),
             'mutually_exclusive_game_status':dict(classes),'review_counts':dict(review_counts),'review_languages':dict(language_counts),
             'all_new_raw_receipts':len(rawpaths),'all_new_network_attempts_in_saved_receipts':attempts,'raw_receipt_final_http_statuses':dict(rawstatus),
             'saved_attempt_http_statuses':dict(attempt_statuses),'saved_non_http_attempt_error_types':dict(attempt_errors),
             'network_attempt_count_excludes_uncommitted_requests_interrupted_by_environment_or_controlled_stop':True,
             'parquet_library_version':pa.__version__,'strict_original_training_ready':0,'failed_values_imputed_zero':False,
             'exports':[{'file':fn,'bytes':(OUT/fn).stat().st_size,'sha256':core.sha(OUT/fn)} for fn in outfiles]}
    core.atomic_json(OUT/'final_data_summary.json',summary)
    old_completion=OUT/'completion_before_final_verification.json'
    if (OUT/'completion.json').exists() and not old_completion.exists():old_completion.write_bytes((OUT/'completion.json').read_bytes())
    final_progress={'queue_rows':len(q),'completed_games':len(q),'pending_games':0,'successful_count_games':summary['firstweek_summary_success'],
        'count_statuses':dict(collections.Counter(c['validation_status'] for c in counts)),
        'positive_firstweek_games':summary['approval_available_games'],'explicit_zero_firstweek_games':summary['explicit_zero_firstweek_games'],
        'games_with_negative_reviews':summary['with_negative_reviews'],'negative_index_total':sum(c.get('window_total_negative') or 0 for c in counts),
        'complete_negative_games':summary['negative_retrieval_complete_games'],'partial_negative_games':summary['negative_retrieval_partial_games'],
        'negative_reviews_retrieved':review_counts['returned_records'],'stable_trilingual_reviews':review_counts['stable_trilingual_text'],
        'eligible_nonempty_pain_texts':review_counts['eligible_nonempty_pain_texts'],'eligible_pain_text_missing_or_blank':review_counts['eligible_pain_text_missing_or_blank'],
        'games_with_playtime_features':summary['playtime_available_games'],'updated_at_utc':core.now(),'queue_finished':True,'final_export':True,
        'finalized_after_transport_repair_and_bounded_verification':True,'network_requests':attempts,
        'network_request_count_basis':'recorded attempts in new primary-frame receipts; uncommitted interrupted requests excluded',
        'http_statuses':dict(attempt_statuses),'non_http_attempt_error_types':dict(attempt_errors),
        'analysis_requires_primary_frame_ready_marker':True,'strict_original_training_ready':False}
    core.atomic_json(OUT/'progress.json',final_progress);core.atomic_json(OUT/'completion.json',final_progress)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
