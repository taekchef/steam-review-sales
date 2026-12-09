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

def main():
    qpath=OUT/'final_queue.csv' if (OUT/'final_queue.csv').exists() else OUT/'fixed_queue.csv'
    queue=core.read_csv(qpath);q={int(r['app_id']):r for r in queue}
    counts=[];features=[];pages=[];classes=collections.Counter();language_counts=collections.Counter();review_counts=collections.Counter();byyear={}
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
    rawpaths=sorted((OUT/'raw').glob('*.json'));rawstatus=collections.Counter();attempts=0
    for path in rawpaths:
        receipt=json.loads(path.read_text());attempts+=len(receipt.get('attempts',[]));rawstatus[str(receipt.get('http_status'))]+=1
    sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
    import pandas as pd
    import pyarrow as pa
    import pyarrow.json as paj
    import pyarrow.parquet as pq
    for basename in ['firstweek_counts','negative_game_features','pagination_receipts','coverage_by_launch_year']:
        frame=pd.read_csv(OUT/f'{basename}.csv',encoding='utf-8-sig',low_memory=False,dtype={'app_id':'Int64','name':'string'})
        frame.to_parquet(OUT/f'{basename}.parquet',index=False,compression='zstd')
    with paj.open_json(OUT/'negative_reviews_all_languages.jsonl',read_options=paj.ReadOptions(block_size=16*1024*1024)) as reader:
        writer=None
        try:
            for batch in reader:
                if writer is None:writer=pq.ParquetWriter(OUT/'negative_reviews_all_languages.parquet',batch.schema,compression='zstd')
                writer.write_batch(batch)
        finally:
            if writer is not None:writer.close()
    outfiles=['firstweek_counts.csv','firstweek_counts.parquet','negative_game_features.csv','negative_game_features.parquet',
              'negative_reviews_all_languages.jsonl','negative_reviews_all_languages.parquet','pagination_receipts.csv','pagination_receipts.parquet',
              'coverage_by_launch_year.csv','coverage_by_launch_year.parquet','mutually_exclusive_game_status.csv']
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
             'mutually_exclusive_game_status':dict(classes),'review_counts':dict(review_counts),'review_languages':dict(language_counts),
             'all_new_raw_receipts':len(rawpaths),'all_new_network_attempts_in_saved_receipts':attempts,'raw_receipt_final_http_statuses':dict(rawstatus),
             'parquet_library_version':pa.__version__,'strict_original_training_ready':0,'failed_values_imputed_zero':False,
             'exports':[{'file':fn,'bytes':(OUT/fn).stat().st_size,'sha256':core.sha(OUT/fn)} for fn in outfiles]}
    core.atomic_json(OUT/'final_data_summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
