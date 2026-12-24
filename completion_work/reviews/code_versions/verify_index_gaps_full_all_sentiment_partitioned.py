#!/usr/bin/env python3
"""Resolve retrievable negative-index gaps through the all-sentiment endpoint.

Only games with actual missing IDs are queried. Cases where the negative filter
returns a now-positive review are already directly evidenced and need no extra
bulk query. Original per-game states are preserved before any additions.
"""
import argparse,concurrent.futures,collections,json,shutil
from pathlib import Path
import collect_full_reviews as core

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent.parent
BACKUP=OUT/'game_state_before_gap_verification'

def retrieve_interval(r,throttle,start,end,part_index):
    """Retrieve one disjoint range; analysis eligibility keeps the full week."""
    query_row={**r,'window_start':start,'window_end':end}
    unique={};pages=[];indices=[];cursor=None;seen=set();page=0;stop=None;duplicate_conflict=False;invalid_ids=0;interval_payload_valid=True;duplicate_ids_seen=0;first_summary=None
    while True:
        rec,rawpath,reused=core.fetch(core.payload(query_row,0,cursor),throttle)
        data=(rec.get('response') or {}).get('response') or {};rv=data.get('reviews');matching=core.integer(data.get('total_matching'))
        if page==0:
            qs=data.get('query_summary') or {}
            nn=[core.integer(qs.get(k)) for k in ['total_reviews','total_positive','total_negative']]
            first_summary={'total':nn[0],'positive':nn[1],'negative':nn[2],
                           'valid':all(n is not None for n in nn) and nn[0]==matching and nn[1]+nn[2]==nn[0]}
        page_row=core.page_info(rec,rawpath,'all_gap_verification',page,reused)
        page_row.update({'verification_partition_index':part_index,'verification_interval_start':start,'verification_interval_end':end})
        pages.append(page_row)
        if matching is not None:indices.append(matching)
        if matching==0 and rv is None:
            qs=data.get('query_summary') or {}
            if all(core.integer(qs.get(k))==0 for k in ['total_reviews','total_positive','total_negative']):rv=[]
        if rec.get('http_status')!=200 or not isinstance(rv,list):stop='http_or_missing_reviews_field';break
        for review in rv:
            rr=core.review_row(review,r,page,rec,rawpath);rid=rr['recommendationid']
            if not rid:invalid_ids+=1;continue
            interval_payload_valid=interval_payload_valid and rr['timestamp_created'] is not None and start<=rr['timestamp_created']<=end
            if rid in unique:duplicate_ids_seen+=1
            if rid in unique and any(unique[rid][k]!=rr[k] for k in ['review_text','timestamp_created','timestamp_updated','voted_up','author_playtime_at_review_minutes']):
                duplicate_conflict=True;unique[rid]['duplicate_payload_conflict']=True;unique[rid]['eligible_trilingual_unmodified']=False;unique[rid]['eligible_trilingual_unmodified_with_playtime']=False
            if rid not in unique:unique[rid]=rr
        if matching is not None and len(unique)>=matching:stop='all_sentiment_index_reached';break
        nxt=data.get('cursor')
        if not rv:stop='empty_page_before_all_index';break
        if not nxt or nxt==cursor or nxt in seen:stop='all_cursor_exhausted_or_repeated';break
        seen.add(nxt);cursor=nxt;page+=1
    index=indices[0] if indices and len(set(indices))==1 else None
    payload_valid=interval_payload_valid and all(x['in_requested_created_window'] and x['is_steam_purchase_explicit'] and isinstance(x['voted_up'],bool) for x in unique.values())
    complete=index is not None and index==len(unique) and not duplicate_conflict and not invalid_ids and payload_valid and first_summary['valid']
    info={'partition_index':part_index,'date_range_start':start,'date_range_end':end,'index':index,'unique_returned':len(unique),
          'payload_valid':payload_valid,'missing_ids':invalid_ids,'duplicate_ids_seen':duplicate_ids_seen,'duplicate_conflict':duplicate_conflict,
          'first_summary':first_summary,'complete':complete,'stop_reason':stop,'page_count':len(pages)}
    return unique,pages,info

def verify(path,throttle,queue):
    state=json.loads(path.read_text());counts=state['counts'];summary=state['summary'];appid=int(counts['app_id'])
    r=dict(queue[(appid,int(counts['window_start']),int(counts['window_end']))])
    r.update({'app_id':appid,'launch_ts':int(r.get('launch_ts') or r['window_start']),'window_start':int(counts['window_start']),'window_end':int(counts['window_end'])})
    large=(counts.get('window_total_reviews') or 0)>=10000
    ranges=[(a,min(a+21599,r['window_end']),i) for i,a in enumerate(range(r['window_start'],r['window_end']+1,21600))] if large else [(r['window_start'],r['window_end'],0)]
    assert ranges[0][0]==r['window_start'] and ranges[-1][1]==r['window_end']
    assert all(ranges[i][1]+1==ranges[i+1][0] for i in range(len(ranges)-1))
    if len(ranges)>1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures=[pool.submit(retrieve_interval,r,throttle,a,b,i) for a,b,i in ranges]
            parts=[future.result() for future in futures]
    else:parts=[retrieve_interval(r,throttle,*ranges[0])]
    unique={};pages=[];part_info=[];duplicate_conflict=False;cross_partition_duplicate_ids=[]
    for part_reviews,part_pages,info in parts:
        pages.extend(part_pages);part_info.append(info);duplicate_conflict=duplicate_conflict or info['duplicate_conflict']
        for rid,review in part_reviews.items():
            if rid in unique:
                duplicate_conflict=True;cross_partition_duplicate_ids.append(rid)
                unique[rid]['duplicate_payload_conflict']=True;unique[rid]['eligible_trilingual_unmodified']=False;unique[rid]['eligible_trilingual_unmodified_with_playtime']=False
            else:unique[rid]=review
    all_index=sum(p['index'] for p in part_info) if all(p['index'] is not None for p in part_info) else None
    all_payload_valid=all(p['payload_valid'] and not p['missing_ids'] for p in part_info)
    index_matches_whole=all_index is not None and all_index==counts.get('window_total_reviews')
    stop=part_info[0]['stop_reason'] if len(part_info)==1 else ('all_partition_indices_reached' if all(p['complete'] for p in part_info) and index_matches_whole else 'one_or_more_partitions_incomplete_or_whole_index_difference')
    raw_negative={str(x['recommendationid']):x for x in state['reviews']}
    additions=[]
    for rid,x in unique.items():
        if x['is_negative_explicit'] and x['is_steam_purchase_explicit'] and x['in_requested_created_window'] and rid not in raw_negative:
            additions.append(rid);raw_negative[rid]=x
    valid_all_neg=[x for x in unique.values() if x['is_negative_explicit'] and x['is_steam_purchase_explicit'] and x['in_requested_created_window']]
    verification={'app_id':appid,'window_id':counts.get('window_id'),'window_start':counts['window_start'],'window_end':counts['window_end'],
                  'initial_negative_index':summary['negative_index_count_during_fetch'],
                  'initial_negative_returned':summary['negative_reviews_retrieved_unique'],'all_sentiment_index':all_index,
                  'all_sentiment_unique_returned':len(unique),'all_sentiment_valid_negatives':len(valid_all_neg),
                  'new_negative_ids_recovered':additions,'all_records_valid_window_purchase':all_payload_valid,
                  'all_sentiment_complete':all_index==len(unique) and index_matches_whole and all(p['complete'] for p in part_info) and not duplicate_conflict and all_payload_valid,
                  'whole_window_summary_index':counts.get('window_total_reviews'),'partition_index_sum_matches_whole_window':index_matches_whole,
                  'retrieval_partition_count':len(ranges),'retrieval_partition_seconds':21600 if large else 604800,
                  'partitions':part_info,'cross_partition_duplicate_ids':cross_partition_duplicate_ids,'analysis_window_and_edit_deadline_unchanged':True,
                  'partition_positive_index_sum':sum(p['first_summary']['positive'] for p in part_info) if all(p['first_summary']['valid'] for p in part_info) else None,
                  'partition_negative_index_sum':sum(p['first_summary']['negative'] for p in part_info) if all(p['first_summary']['valid'] for p in part_info) else None,
                  'stop_reason':stop,'page_count':len(pages),'completed_at_utc':core.now()}
    BACKUP.mkdir(exist_ok=True)
    if not (BACKUP/path.name).exists():shutil.copyfile(path,BACKUP/path.name)
    state['all_sentiment_gap_verification']=verification;state['pages'].extend(pages)
    if additions:
        known=summary['negative_index_count_during_fetch'];valid=[x for x in raw_negative.values() if x['is_negative_explicit'] and x['is_steam_purchase_explicit'] and x['in_requested_created_window']]
        transport_complete=known is not None and known==len(raw_negative)==len(valid) and not duplicate_conflict
        newsummary=core.features(r,counts,raw_negative,state['pages'],[known] if known is not None else [],
                                 'gap_recovered_by_all_sentiment_pagination' if transport_complete else 'partial_after_all_sentiment_gap_verification',
                                 invalid_ids=summary['missing_recommendation_ids'],duplicates=summary['duplicate_review_ids_seen'],
                                 conflicts=summary['duplicate_payload_conflicts']+int(duplicate_conflict),error=not transport_complete,
                                 method='negative_pagination_plus_all_sentiment_gap_recovery')
        state['summary']=newsummary;state['reviews']=list(raw_negative.values())
    state['summary']['gap_verification_performed']=True;state['summary']['gap_verification_new_ids']=len(additions)
    state['summary']['gap_verification_all_index_complete']=verification['all_sentiment_complete']
    core.atomic_json(path,state)
    core.atomic_json(OUT/'gap_verification'/f'{path.stem}.json',{'summary':verification,'pages':pages,
                     'returned_review_ids':list(unique),'returned_negative_review_ids':[r['recommendationid'] for r in valid_all_neg]})
    print(json.dumps(verification),flush=True);return verification

def main():
    global OUT,BACKUP
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--directory',choices=['primary','actual_supplement','provider_supplement','external_net_supplement','verified_early_paid_supplement'],default='primary');args=p.parse_args()
    if args.directory!='primary':
        OUT=OUT/args.directory;BACKUP=OUT/'game_state_before_gap_verification';core.OUT=OUT;core.RAW=OUT/'raw';core.STATES=OUT/'game_state'
    completion=json.loads((OUT/'completion.json').read_text())
    if not completion['queue_finished']:raise RuntimeError('Wait for the full queue before supplementary network requests.')
    queuepath=OUT/'final_queue.csv' if (OUT/'final_queue.csv').exists() else OUT/'fixed_queue.csv'
    queue_rows=core.read_csv(queuepath)
    queue={(int(r['app_id']),int(r['window_start']),int(r['window_end'])):r for r in queue_rows}
    protocols={r.get('window_protocol_id') for r in queue_rows if r.get('window_protocol_id')}
    if len(protocols)>1:raise RuntimeError('One collection frame must have one explicit window protocol')
    if protocols:core.PROTOCOL=next(iter(protocols))
    gaps=[];sentiment=[];prior_verifications=[]
    for path in sorted(core.STATES.glob('*.json')):
        s=json.loads(path.read_text());f=s['summary']
        if f['negative_retrieval_complete'] is not False:continue
        expected=f.get('negative_index_count_during_fetch')
        if expected is not None and expected>f['negative_reviews_retrieved_unique']:
            prior=ROOT/'fullscale_work/launch/negative_features_v1'/f"fallback_all_reviews_{s['counts']['app_id']}.json"
            if args.directory=='primary' and prior.exists():
                old=json.loads(prior.read_text())
                if old['negative_filter_initial_index']==expected and old['all_review_index']==s['counts']['window_total_reviews']:
                    prior_verifications.append({'app_id':s['counts']['app_id'],'prior_verification_file':str(prior.relative_to(ROOT)),
                                                'prior_verification_sha256':core.sha(prior),'all_sentiment_unique_returned':old['all_reviews_returned'],
                                                'all_sentiment_index':old['all_review_index'],'all_sentiment_valid_negatives':old['explicit_negative_returned'],
                                                'additional_negative_ids':old['additional_negative_ids']})
                    continue
            if 'all_sentiment_gap_verification' not in s:gaps.append(path)
        else:sentiment.append({'app_id':s['counts']['app_id'],'window_id':s['counts'].get('window_id'),
                              'window_start':s['counts']['window_start'],'window_end':s['counts']['window_end'],
                              'reason':'explicit_nonnegative_or_other_payload_conflict' if s['counts']['window_query_success'] else 'unresolved_firstweek_summary',
                              'not_explicit_negative':f['not_explicit_negative_reviews']})
    gap_appids=sorted({int(json.loads(path.read_text())['counts']['app_id']) for path in gaps})
    planned_intervals=[]
    for path in gaps:
        c=json.loads(path.read_text())['counts'];step=21600 if (c.get('window_total_reviews') or 0)>=10000 else 604800
        for i,start in enumerate(range(c['window_start'],c['window_end']+1,step)):
            planned_intervals.append({'state_key':path.stem,'app_id':c['app_id'],'window_id':c.get('window_id'),
                'analysis_window_start':c['window_start'],'analysis_window_end':c['window_end'],'analysis_window_protocol_id':c['window_protocol_id'],
                'partition_index':i,'request_date_range_start':start,'request_date_range_end':min(start+step-1,c['window_end']),
                'review_type':0,'purchase_type':0,'num_per_page':100,'original_whole_all_index':c.get('window_total_reviews')})
    plan={'created_at_utc':core.now(),'gap_games':gap_appids,'gap_window_state_keys':[path.stem for path in gaps],'directly_evidenced_sentiment_conflicts':sentiment,
          'prior_verifications_reused':prior_verifications,'maximum_global_requests_per_second':4,'maximum_inflight_http_requests':16,'workers':8,'no_missing_review_fabrication':True,
          'large_window_all_review_index_threshold_for_execution_partitioning':10000,'large_window_partition_seconds':21600,
          'partition_endpoints':'integer seconds; part [start + k*21600, min(start + (k+1)*21600 - 1, end)]',
          'one_bounded_alternative_round_only':True,'analysis_window_and_full_week_edit_deadline_unchanged':True,
          'planned_retrieval_intervals':len(planned_intervals)}
    core.atomic_json(OUT/'gap_verification_plan.json',plan)
    if planned_intervals:core.atomic_csv(OUT/'gap_verification_intervals.csv',planned_intervals)
    if not args.execute:print(json.dumps(plan,indent=2));return
    if not (OUT/'gap_verification_initial_execution_plan.json').exists():
        core.atomic_json(OUT/'gap_verification_initial_execution_plan.json',plan)
    (OUT/'gap_verification').mkdir(exist_ok=True);throttle=core.Throttle(4);outputs=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(verify,p,throttle,queue) for p in gaps]
        for future in concurrent.futures.as_completed(futures):outputs.append(future.result())
    all_outputs=[]
    for path in sorted(core.STATES.glob('*.json')):
        state=json.loads(path.read_text())
        if state.get('all_sentiment_gap_verification'):all_outputs.append(state['all_sentiment_gap_verification'])
    core.atomic_json(OUT/'gap_verification_summary.json',{'completed_at_utc':core.now(),'games_checked':len({x['app_id'] for x in all_outputs}),'windows_checked':len(all_outputs),
        'windows_checked_this_execution':len(outputs),'new_negative_ids_recovered_this_execution':sum(len(x['new_negative_ids_recovered']) for x in outputs),
        'new_negative_ids_recovered':sum(len(x['new_negative_ids_recovered']) for x in all_outputs),'results':all_outputs,
        'prior_verifications_reused':prior_verifications,'direct_sentiment_conflicts_not_requeried':sentiment,**throttle.summary()})

if __name__=='__main__':main()
