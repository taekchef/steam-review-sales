#!/usr/bin/env python3
"""Independent recomputation of collected windows, negative masks and features.

This script does not import the collector. A finished queue is required unless
--allow-partial is explicit. It never performs network requests or edits inputs.
"""
import argparse,collections,csv,datetime as dt,hashlib,json,statistics
from pathlib import Path
OUT=Path(__file__).resolve().parent
ROOT=OUT.parent.parent
COMMON_REVIEW_FIELDS=['app_id','recommendationid','language','review_text','timestamp_created','timestamp_updated','author_playtime_at_review_minutes','voted_up','steam_purchase','window_protocol_id','window_start','window_end','eligible_trilingual_unmodified','eligible_trilingual_unmodified_with_playtime']
def review_digest_piece(row):
    return (json.dumps({k:row.get(k) for k in COMMON_REVIEW_FIELDS},ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()

def rows(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--allow-partial',action='store_true');args=ap.parse_args()
    queue_path=OUT/'final_queue.csv' if (OUT/'final_queue.csv').exists() else OUT/'fixed_queue.csv'
    queue=rows(queue_path);q={int(r['app_id']):r for r in queue};errors=[];counts=collections.Counter();examples=collections.defaultdict(list)
    statefiles=sorted((OUT/'game_state').glob('*.json'),key=lambda p:int(p.stem));seen=set();reviewids=set();duplicate_global=0;receipt_paths=set();state_corpus_hash=hashlib.sha256()
    for path in statefiles:
        s=json.loads(path.read_text());c=s['counts'];f=s['summary'];rv=s['reviews'];appid=int(c['app_id'])
        def check(condition,label):
            if not condition:errors.append({'app_id':appid,'check':label})
        check(appid not in seen,'unique_appid');seen.add(appid);check(appid in q,'belongs_to_fixed_queue')
        start=int(q[appid]['launch_ts'])//86400*86400;end=start+604799
        check(int(q[appid]['launch_ts'])<=int(dt.datetime(2026,12,8,16,tzinfo=dt.timezone.utc).timestamp())-60*86400,'mature_at_fixed_shanghai_cutoff')
        check(str(q[appid]['official_app_type_code'])=='0','official_game_type_not_nongame')
        check(c['window_start']==start and c['window_end']==end,'counts_exact_utc_calendar_window')
        check(f['window_start']==start and f['window_end']==end,'features_exact_utc_calendar_window')
        check(c['window_protocol_id']=='steam_utc_launch_date_calendar_day1_to_day7_v1','window_protocol')
        check(f.get('window_protocol_id')==c['window_protocol_id'],'features_window_protocol')
        check(c['training_ready'] is False and f['training_ready'] is False,'not_promoted_to_exact_original_training')
        if c['window_query_success']:
            nn=[c[k] for k in ['window_total_reviews','window_total_positive','window_total_negative']]
            check(all(isinstance(n,int) and not isinstance(n,bool) and n>=0 for n in nn),'explicit_nonnegative_integer_counts')
            check(nn[1]+nn[2]==nn[0],'summary_positive_negative_sum')
            counts['count_success']+=1;counts['firstweek_reviews']+=nn[0];counts['negative_summary_index']+=nn[2]
            counts['positive_firstweek_games' if nn[0]>0 else 'explicit_zero_firstweek_games']+=1
            counts['negative_games' if nn[2]>0 else 'no_negative_games']+=1
            if c.get('approval_rate') is not None:check(nn[0]>0 and abs(c['approval_rate']-nn[1]/nn[0])<1e-12,'approval_exact_fraction')
            if nn[0]==0:check(c.get('approval_rate') is None,'zero_denominator_approval_missing')
        else:
            counts['count_failed']+=1
            check(all(c.get(k) is None for k in ['window_total_reviews','window_total_positive','window_total_negative']),'failed_not_zero_imputed')
        if c.get('response_receipt'):receipt_paths.add(c['response_receipt'])
        for p in s['pages']:
            if p.get('receipt_file'):receipt_paths.add(p['receipt_file'])
        seen_local=set();valid=[];eligible=[];times=[]
        for r in rv:
            state_corpus_hash.update(review_digest_piece(r))
            check(r.get('app_id')==appid and r.get('window_start')==start and r.get('window_end')==end,'review_window_identity')
            check(r.get('window_protocol_id')==c['window_protocol_id'],'review_window_protocol')
            rid=str(r['recommendationid']);key=(appid,rid)
            check(rid not in seen_local,'no_duplicate_review_id_within_game');seen_local.add(rid)
            if key in reviewids:duplicate_global+=1
            reviewids.add(key)
            created=r['timestamp_created'];updated=r['timestamp_updated'];play=r['author_playtime_at_review_minutes']
            window=isinstance(created,int) and not isinstance(created,bool) and start<=created<=end
            neg=r['voted_up'] is False;purchase=r['steam_purchase'] is True;lang=r['language'] in {'english','schinese','tchinese'}
            stable=isinstance(updated,int) and isinstance(created,int) and created<=updated<=end
            timed=isinstance(play,int) and not isinstance(play,bool) and play>=0
            good=window and neg and purchase and lang and stable and not r['duplicate_payload_conflict']
            check(r['in_requested_created_window']==window,'review_window_mask')
            check(r['is_negative_explicit']==neg,'negative_mask')
            check(r['is_steam_purchase_explicit']==purchase,'purchase_mask')
            check(r['analysis_language']==lang,'language_mask')
            check(r['not_modified_after_week1_end']==stable,'edit_time_mask')
            check(r['eligible_trilingual_unmodified']==good,'eligible_text_mask')
            check(r['eligible_trilingual_unmodified_with_playtime']==(good and timed),'eligible_playtime_mask')
            if window and neg and purchase:valid.append(r)
            if good:eligible.append(r)
            if good and timed:times.append(play)
        check(f['negative_reviews_retrieved_unique']==len(rv),'feature_raw_negative_count')
        check(f['negative_reviews_valid_window_purchase_sentiment']==len(valid),'feature_valid_negative_count')
        check(f['trilingual_negative_reviews_not_modified_after_week1']==len(eligible),'feature_eligible_count')
        check(f['eligible_negative_reviews_with_playtime']==len(times),'feature_playtime_count')
        check(f['eligible_negative_reviews_missing_playtime']==len(eligible)-len(times),'feature_missing_playtime_count')
        check(f['negative_playtime_at_review_median_minutes']==(statistics.median(times) if times else None),'median_recomputed')
        check(f['negative_under_2h_count']==(sum(t<120 for t in times) if times else None),'under_120_count_recomputed')
        expected=sum(t<120 for t in times)/len(times) if times else None
        check(f['negative_under_2h_fraction']==expected,'under_120_fraction_recomputed')
        if f['negative_retrieval_complete'] is True:
            counts['complete_negative_games']+=1
            check(f['negative_index_count_during_fetch']==len(rv)==len(valid),'complete_means_exact_index_and_valid_rows')
            check(not f['missing_recommendation_ids'] and not f['duplicate_payload_conflicts'],'complete_means_no_id_or_payload_conflict')
        elif f['negative_retrieval_complete'] is False:
            counts['partial_negative_games']+=1
            if len(examples['partial_negative'])<30:examples['partial_negative'].append({'app_id':appid,'reason':f['pagination_stop_reason'],'expected':f['negative_index_count_during_fetch'],'returned':len(rv)})
        else:
            counts['negative_not_applicable_games']+=1
            check(c['window_total_negative']==0,'negative_na_only_explicit_zero')
        counts['returned_negative_records']+=len(rv);counts['valid_negative_records']+=len(valid);counts['stable_trilingual_records']+=len(eligible);counts['stable_trilingual_with_playtime']+=len(times)
        if times:counts['games_with_playtime_features']+=1
        counts['duplicate_payload_conflicts']+=f['duplicate_payload_conflicts'];counts['missing_review_ids']+=f['missing_recommendation_ids']
    missing_ids=sorted(set(q)-seen)
    if not args.allow_partial and missing_ids:errors.append({'check':'full_queue_finished','missing':len(missing_ids)})
    if not args.allow_partial:
        csvcounts={int(r['app_id']):r for r in rows(OUT/'firstweek_counts.csv')}
        csvfeatures={int(r['app_id']):r for r in rows(OUT/'negative_game_features.csv')}
        if set(csvcounts)!=seen or set(csvfeatures)!=seen:errors.append({'check':'csv_id_sets_equal_state_ids'})
        for appid in sorted(seen & set(csvcounts) & set(csvfeatures)):
            state=json.loads((OUT/'game_state'/f'{appid}.json').read_text())
            for k in ['window_query_success','window_total_reviews','window_total_positive','window_total_negative','window_start','window_end']:
                expected='' if state['counts'].get(k) is None else str(state['counts'][k])
                if csvcounts[appid].get(k)!=expected:errors.append({'app_id':appid,'check':'csv_count_matches_state','field':k})
            for k in ['negative_retrieval_complete','negative_reviews_retrieved_unique','eligible_negative_reviews_with_playtime','negative_playtime_at_review_median_minutes','negative_under_2h_fraction']:
                expected='' if state['summary'].get(k) is None else str(state['summary'][k])
                if csvfeatures[appid].get(k)!=expected:errors.append({'app_id':appid,'check':'csv_feature_matches_state','field':k})
            nonempty=sum(r['eligible_trilingual_unmodified'] and isinstance(r.get('review_text'),str) and bool(r['review_text'].strip()) and not r['duplicate_payload_conflict'] for r in state['reviews'])
            empty=sum(r['eligible_trilingual_unmodified'] and (not isinstance(r.get('review_text'),str) or not r['review_text'].strip()) for r in state['reviews'])
            if int(csvfeatures[appid].get('eligible_nonempty_pain_texts','-1'))!=nonempty or int(csvfeatures[appid].get('eligible_pain_text_missing_or_blank','-1'))!=empty:
                errors.append({'app_id':appid,'check':'pain_text_availability_counts'})
            above_week=sum(r['eligible_trilingual_unmodified_with_playtime'] and r['author_playtime_at_review_minutes']>10080 for r in state['reviews'])
            if int(csvfeatures[appid].get('eligible_playtime_records_above_7_calendar_days','-1'))!=above_week:errors.append({'app_id':appid,'check':'playtime_above_week_diagnostic_count'})
        exported_hash=hashlib.sha256();exported_records=0
        with (OUT/'negative_reviews_all_languages.jsonl').open(encoding='utf-8') as stream:
            for line in stream:
                r=json.loads(line);exported_records+=1;exported_hash.update(review_digest_piece(r))
                text=r.get('review_text');nonempty=isinstance(text,str) and bool(text.strip())
                expected=bool(r['eligible_trilingual_unmodified'] and nonempty and not r['duplicate_payload_conflict'])
                if r.get('eligible_nonempty_pain_text')!=expected:errors.append({'app_id':r['app_id'],'check':'exported_nonempty_text_mask'})
        if exported_records!=counts['returned_negative_records'] or exported_hash.hexdigest()!=state_corpus_hash.hexdigest():errors.append({'check':'exported_corpus_exact_common_fields_match_game_states'})
    missing_receipts=[p for p in receipt_paths if not (ROOT/p).exists()]
    if missing_receipts:errors.append({'check':'receipt_files_exist','missing':missing_receipts[:20]})
    summary={'audit_version':'independent_review_recompute_v1','created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
             'pass':not errors,'queue_rows':len(q),'states_audited':len(statefiles),'remaining_queue':len(missing_ids),'partial_run_allowed':args.allow_partial,
             'counts':dict(counts),'global_duplicate_app_review_pairs':duplicate_global,'distinct_receipts_referenced':len(receipt_paths),
             'missing_receipt_count':len(missing_receipts),'errors':errors[:100],'error_count':len(errors),'examples':dict(examples),
             'source_hashes':{str(p.relative_to(OUT)):sha(p) for p in [queue_path,OUT/'firstweek_counts.csv',OUT/'negative_game_features.csv']},
             'not_claimed':'Full original first-paid launch verification, historical frozen review availability, actual sales or exact day7/day60 labels'}
    (OUT/'independent_recompute_qa.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False,indent=2))
    if errors:raise SystemExit(1)
if __name__=='__main__':main()
