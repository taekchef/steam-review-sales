#!/usr/bin/env python3
"""Independent window-keyed checks for actual-income and provider scenarios."""
import argparse,collections,csv,hashlib,json,statistics
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parent.parent
def rows(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def key(row):return int(row['app_id']),int(row['window_start']),int(row['window_end'])
def review_piece(row):return (json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
def check_directory(name):
    out=BASE/name;queue=rows(out/'fixed_queue.csv');counts={key(r):r for r in rows(out/'firstweek_counts.csv')};features={key(r):r for r in rows(out/'negative_game_features.csv')}
    errors=[];summary=collections.Counter();seen_reviews=set();receipts=set();state_corpus_hash=hashlib.sha256()
    if len(counts)!=len(queue) or len(features)!=len(queue):errors.append('Output window cardinality differs from fixed queue')
    if set(counts)!={key(r) for r in queue} or set(features)!={key(r) for r in queue}:errors.append('Output keys differ from fixed queue')
    for q in queue:
        k=key(q);appid,start,end=k;window_id=q.get('window_id') or str(appid);file=out/'game_state'/f'{window_id}.json'
        state=json.loads(file.read_text());c=state['counts'];f=state['summary'];rv=state['reviews'];times=[];eligible=0;valid=0;nonempty_texts=blank_texts=0;local_ids=set()
        def check(ok,message):
            if not ok:errors.append({'window_id':window_id,'check':message})
        check(key(c)==k and key(f)==k,'state counts/features window keys')
        check(end-start==604799 and start%86400==0,'inclusive seven UTC calendar days')
        expected=q.get('window_protocol_id') or 'steam_utc_launch_date_calendar_day1_to_day7_v1'
        check(c['window_protocol_id']==expected and f['window_protocol_id']==expected,'window protocol matches queue')
        check(c['training_ready'] is False and f['training_ready'] is False,'not promoted to exact original training')
        if c['window_query_success']:
            n=[c[x] for x in ['window_total_reviews','window_total_positive','window_total_negative']]
            check(all(isinstance(x,int) and not isinstance(x,bool) and x>=0 for x in n) and n[1]+n[2]==n[0],'explicit count integers and sum')
            summary['count_success']+=1
        else:summary['count_failed']+=1;check(c['window_total_reviews'] is None,'unknown is not zero')
        for review in rv:
            state_corpus_hash.update(review_piece(review))
            check(key(review)==k,'review window identity')
            check(review.get('window_protocol_id')==expected,'review window protocol')
            if q.get('window_id'):check(review.get('window_id')==q['window_id'],'explicit review window_id')
            rid=review['recommendationid'];check(rid not in local_ids,'unique review ID within window');local_ids.add(rid);seen_reviews.add((appid,rid))
            created=review['timestamp_created'];updated=review['timestamp_updated'];play=review['author_playtime_at_review_minutes']
            window=isinstance(created,int) and start<=created<=end;negative=review['voted_up'] is False;purchase=review['steam_purchase'] is True
            stable=isinstance(updated,int) and isinstance(created,int) and created<=updated<=end
            good=window and negative and purchase and stable and review['language'] in {'english','schinese','tchinese'} and not review['duplicate_payload_conflict']
            timed=isinstance(play,int) and not isinstance(play,bool) and play>=0
            check(review['eligible_trilingual_unmodified']==good,'stable trilingual negative mask')
            check(review['eligible_trilingual_unmodified_with_playtime']==(good and timed),'playtime mask')
            nonempty=isinstance(review.get('review_text'),str) and bool(review['review_text'].strip())
            check(review['eligible_nonempty_pain_text']==(good and nonempty),'pain text availability mask')
            nonempty_texts+=good and nonempty;blank_texts+=good and not nonempty
            valid+=window and negative and purchase;eligible+=good
            if good and timed:times.append(play)
        check(f['negative_reviews_retrieved_unique']==len(rv),'negative returned count')
        check(f['negative_reviews_valid_window_purchase_sentiment']==valid,'valid negative count')
        check(f['trilingual_negative_reviews_not_modified_after_week1']==eligible,'eligible text count')
        check(f['eligible_negative_reviews_with_playtime']==len(times),'valid playtime count')
        check(f['eligible_nonempty_pain_texts']==nonempty_texts and f['eligible_pain_text_missing_or_blank']==blank_texts,'pain text availability counts')
        above_week=sum(r['eligible_trilingual_unmodified_with_playtime'] and r['author_playtime_at_review_minutes']>10080 for r in rv)
        check(f['eligible_playtime_records_above_7_calendar_days']==above_week,'playtime above-week diagnostic count')
        check(f['negative_playtime_at_review_median_minutes']==(statistics.median(times) if times else None),'median')
        check(f['negative_under_2h_fraction']==(sum(t<120 for t in times)/len(times) if times else None),'fraction under120')
        if f['negative_retrieval_complete'] is True:
            check(len(rv)==valid==f['negative_index_count_during_fetch'],'complete negative index and explicit sentiment');summary['complete_negative_windows']+=1
        elif f['negative_retrieval_complete'] is False:summary['partial_negative_windows']+=1
        else:check(c.get('window_total_negative')==0,'not applicable only explicit zero');summary['no_negative_windows']+=1
        summary['returned_records_across_windows']+=len(rv);summary['stable_text_records_across_windows']+=eligible;summary['valid_playtime_records_across_windows']+=len(times)
        summary['eligible_nonempty_pain_texts_across_windows']+=nonempty_texts;summary['eligible_pain_text_missing_or_blank_across_windows']+=blank_texts
        summary['eligible_playtime_records_above_7_calendar_days_across_windows']+=above_week
        if times:summary['playtime_available_windows']+=1
        for r in [c.get('response_receipt')]+[p.get('receipt_file') for p in state['pages']]:
            if r:receipts.add(r)
        for column in ['window_query_success','window_total_reviews','window_total_positive','window_total_negative']:
            check(counts[k].get(column)==('' if c.get(column) is None else str(c[column])),'CSV count agrees: '+column)
        for column in ['negative_retrieval_complete','negative_reviews_retrieved_unique','negative_playtime_at_review_median_minutes','negative_under_2h_fraction']:
            check(features[k].get(column)==('' if f.get(column) is None else str(f[column])),'CSV feature agrees: '+column)
    missing=[r for r in receipts if not(ROOT/r).exists()]
    if missing:errors.append({'missing_receipts':missing})
    exported_hash=hashlib.sha256();exported_records=0
    with (out/'negative_reviews_all_languages.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            review=json.loads(line);exported_hash.update(review_piece(review));exported_records+=1
    if exported_records!=summary['returned_records_across_windows'] or exported_hash.hexdigest()!=state_corpus_hash.hexdigest():
        errors.append('Exported JSONL must exactly match every stored review field and window in queue order')
    result={'frame':name,'pass':not errors,'windows':len(queue),'unique_games':len({int(q['app_id']) for q in queue}),
            'distinct_app_review_ids_across_windows':len(seen_reviews),'statistics':dict(summary),'referenced_receipts':len(receipts),'errors':errors,
            'exported_jsonl_matches_all_stored_review_fields':exported_hash.hexdigest()==state_corpus_hash.hexdigest(),
            'provider_windows_not_counted_as_independent_games':True}
    (out/'independent_recompute_qa.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return result
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--directories',nargs='+',default=['actual_supplement','provider_supplement','external_net_supplement']);args=parser.parse_args()
    result=[check_directory(name) for name in args.directories]
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if any(not x['pass'] for x in result):raise SystemExit(1)
