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

def verify(path,throttle,queue):
    state=json.loads(path.read_text());counts=state['counts'];summary=state['summary'];appid=int(counts['app_id'])
    r=dict(queue[(appid,int(counts['window_start']),int(counts['window_end']))])
    r.update({'app_id':appid,'launch_ts':int(r.get('launch_ts') or r['window_start']),'window_start':int(counts['window_start']),'window_end':int(counts['window_end'])})
    unique={};pages=[];indices=[];cursor=None;seen=set();page=0;stop=None;duplicate_conflict=False
    while True:
        rec,rawpath,reused=core.fetch(core.payload(r,0,cursor),throttle)
        data=(rec.get('response') or {}).get('response') or {};rv=data.get('reviews');matching=core.integer(data.get('total_matching'))
        pages.append(core.page_info(rec,rawpath,'all_gap_verification',page,reused))
        if matching is not None:indices.append(matching)
        if rec.get('http_status')!=200 or not isinstance(rv,list):stop='http_or_missing_reviews_field';break
        for review in rv:
            rr=core.review_row(review,r,page,rec,rawpath);rid=rr['recommendationid']
            if not rid:continue
            if rid in unique and any(unique[rid][k]!=rr[k] for k in ['review_text','timestamp_created','timestamp_updated','voted_up','author_playtime_at_review_minutes']):duplicate_conflict=True
            if rid not in unique:unique[rid]=rr
        if matching is not None and len(unique)>=matching:stop='all_sentiment_index_reached';break
        nxt=data.get('cursor')
        if not rv:stop='empty_page_before_all_index';break
        if not nxt or nxt==cursor or nxt in seen:stop='all_cursor_exhausted_or_repeated';break
        seen.add(nxt);cursor=nxt;page+=1
    raw_negative={str(x['recommendationid']):x for x in state['reviews']}
    additions=[]
    for rid,x in unique.items():
        if x['is_negative_explicit'] and x['is_steam_purchase_explicit'] and x['in_requested_created_window'] and rid not in raw_negative:
            additions.append(rid);raw_negative[rid]=x
    all_index=indices[0] if indices and len(set(indices))==1 else None
    valid_all_neg=[x for x in unique.values() if x['is_negative_explicit'] and x['is_steam_purchase_explicit'] and x['in_requested_created_window']]
    all_payload_valid=all(x['in_requested_created_window'] and x['is_steam_purchase_explicit'] and isinstance(x['voted_up'],bool) for x in unique.values())
    verification={'app_id':appid,'window_id':counts.get('window_id'),'window_start':counts['window_start'],'window_end':counts['window_end'],
                  'initial_negative_index':summary['negative_index_count_during_fetch'],
                  'initial_negative_returned':summary['negative_reviews_retrieved_unique'],'all_sentiment_index':all_index,
                  'all_sentiment_unique_returned':len(unique),'all_sentiment_valid_negatives':len(valid_all_neg),
                  'new_negative_ids_recovered':additions,'all_records_valid_window_purchase':all_payload_valid,
                  'all_sentiment_complete':all_index==len(unique) and not duplicate_conflict and all_payload_valid,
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
    plan={'created_at_utc':core.now(),'gap_games':gap_appids,'gap_window_state_keys':[path.stem for path in gaps],'directly_evidenced_sentiment_conflicts':sentiment,
          'prior_verifications_reused':prior_verifications,'maximum_global_requests_per_second':4,'workers':8,'no_missing_review_fabrication':True}
    core.atomic_json(OUT/'gap_verification_plan.json',plan)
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
