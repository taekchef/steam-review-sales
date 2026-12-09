#!/usr/bin/env python3
"""Complete the entire fixed 14,929-game first-week review queue.

Public Steam IUserReviewsService, UTC launch day counted as day one.
Existing 200 verified summaries and 113 negative corpora are reused, not altered.
No count, missing response, absent text, or absent playtime is imputed as zero.
The output represents surviving retrospective reviews, not a day-seven snapshot.
"""
from __future__ import annotations
import argparse, collections, concurrent.futures, csv, datetime as dt, email.utils
import fcntl, hashlib, json, os, shutil, statistics, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent.parent
OLD=ROOT/'fullscale_work/launch'
QUEUE=OLD/'history_firstweek_queue/full_anchored_firstweek_queue.csv'
TARGET=ROOT/'fullscale_work/new_history/outputs/nicokuo_conditional_candidates_official_utc_calendar_history_utc_assumption_inclusive_calendar.csv'
ENDPOINT='https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/'
PROTOCOL='steam_utc_launch_date_calendar_day1_to_day7_v1'
LANGUAGES={'english','schinese','tchinese'}
RAW=OUT/'raw'; STATES=OUT/'game_state'
for p in (RAW,STATES):p.mkdir(parents=True,exist_ok=True)

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()
def atomic_json(path,value):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def atomic_csv(path,rows):
    if not rows:return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    tmp.replace(path)
def read_csv(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def integer(value):return value if isinstance(value,int) and not isinstance(value,bool) and value>=0 else None
def parse_scalar(value):
    if value=='True':return True
    if value=='False':return False
    if value=='':return None
    try:return int(value)
    except (ValueError,TypeError):
        try:return float(value)
        except (ValueError,TypeError):return value
def typed(row):return {k:parse_scalar(v) for k,v in row.items()}

def add_pain_text_availability(state):
    """Keep blank text out of pain denominators without discarding playtime."""
    available=missing=above_week=0
    for review in state['reviews']:
        text=review.get('review_text');nonempty=isinstance(text,str) and bool(text.strip())
        review['review_text_nonempty']=nonempty
        review['eligible_nonempty_pain_text']=bool(review['eligible_trilingual_unmodified'] and nonempty and not review['duplicate_payload_conflict'])
        available+=review['eligible_nonempty_pain_text']
        missing+=bool(review['eligible_trilingual_unmodified'] and not nonempty)
        play=review.get('author_playtime_at_review_minutes')
        review['playtime_at_review_above_7_calendar_days']=play>10080 if isinstance(play,int) and not isinstance(play,bool) and play>=0 else None
        above_week+=bool(review['eligible_trilingual_unmodified_with_playtime'] and review['playtime_at_review_above_7_calendar_days'])
    state['summary']['eligible_nonempty_pain_texts']=available
    state['summary']['eligible_pain_text_missing_or_blank']=missing
    state['summary']['eligible_playtime_records_above_7_calendar_days']=above_week
    state['summary']['playtime_above_week_is_diagnostic_not_exclusion']=True
    return state

class Throttle:
    def __init__(self,rate):
        self.interval=1/rate;self.lock=threading.Lock();self.next_start=0.;self.blocked_until=0.
        self.requests=0;self.http=collections.Counter();self.start=time.monotonic()
        self.inflight=threading.BoundedSemaphore(16)
        self.recovery_file=Path(__file__).resolve().parent/'rate_limit_recovery_state.json'
        if self.recovery_file.exists():
            saved=json.loads(self.recovery_file.read_text())
            remaining=float(saved['not_before_unix'])-time.time()
            if remaining>0:
                self.blocked_until=time.monotonic()+remaining
                self.interval=max(self.interval,float(saved['request_interval_seconds']))
    def wait(self):
        while True:
            with self.lock:
                n=time.monotonic();wait=max(self.next_start,self.blocked_until)-n
                if wait<=0:self.next_start=n+self.interval;self.requests+=1;return
            time.sleep(min(wait,1.))
    def backoff(self,seconds,status):
        with self.lock:
            self.blocked_until=max(self.blocked_until,time.monotonic()+seconds)
            if status==429:
                self.interval=min(2.,self.interval*1.5)
                atomic_json(self.recovery_file,{'recorded_at_utc':now(),'not_before_unix':time.time()+max(0.,self.blocked_until-time.monotonic()),
                            'request_interval_seconds':self.interval,'status':429,
                            'applies_across_sequential_collection_processes':True})
    def status(self,status):
        with self.lock:self.http[str(status)]+=1
    def summary(self):
        with self.lock:return {'network_requests':self.requests,'http_statuses':dict(self.http),'effective_max_requests_per_second':1/self.interval,'elapsed_seconds':round(time.monotonic()-self.start,1)}

def retry_delay(headers,default):
    value=headers.get('Retry-After') if headers else None
    try:return max(default,float(value))
    except (TypeError,ValueError):
        try:return max(default,(email.utils.parsedate_to_datetime(value)-dt.datetime.now(dt.timezone.utc)).total_seconds())
        except Exception:return default

def fetch(query,throttle,refresh=False):
    qtext=json.dumps(query,sort_keys=True,separators=(',',':'));qhash=hashlib.sha256(qtext.encode()).hexdigest()
    path=RAW/f"{query['appid']}_{qhash[:20]}.json"
    if path.exists() and not refresh:
        receipt=json.loads(path.read_text());assert receipt['query']==query
        if receipt.get('http_status')==200:return receipt,path,True
    url=ENDPOINT+'?'+urllib.parse.urlencode({'input_json':qtext})
    receipt={'query':query,'query_sha256':qhash,'url':url,'http_status':None,'response':None,'attempts':[]}
    for attempt in range(1,4):
        throttle.inflight.acquire();throttle.wait();stamp=now();receipt['fetched_at_utc']=stamp
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'SteamLaunchAcademicResearch/2.0'})
            with urllib.request.urlopen(req,timeout=45) as r:
                body=r.read();status=r.status;receipt['http_date_header']=r.headers.get('Date')
            throttle.status(status);receipt['http_status']=status;receipt['full_response_sha256']=hashlib.sha256(body).hexdigest()
            receipt['response']=json.loads(body)
            receipt['attempts'].append({'attempt':attempt,'at_utc':stamp,'http_status':status});break
        except urllib.error.HTTPError as exc:
            throttle.status(exc.code);receipt['http_status']=exc.code
            receipt['attempts'].append({'attempt':attempt,'at_utc':stamp,'http_status':exc.code,'error':str(exc)})
            if exc.code==429:
                throttle.backoff(retry_delay(exc.headers,30*2**(attempt-1)),exc.code)
                if attempt<3:continue
            elif exc.code>=500 and attempt<3:
                throttle.backoff(retry_delay(exc.headers,5*attempt),exc.code);continue
            break
        except Exception as exc:
            throttle.status(type(exc).__name__)
            receipt['attempts'].append({'attempt':attempt,'at_utc':stamp,'error':type(exc).__name__+': '+str(exc)})
            if attempt<3:throttle.backoff(5*attempt,0)
        finally:throttle.inflight.release()
    if path.exists():
        prior=path.with_name(path.stem+'.prior_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.json')
        shutil.copyfile(path,prior)
    atomic_json(path,receipt);return receipt,path,False

def payload(row,review_type=0,cursor=None):
    query={'appid':int(row['app_id']),'filter':1,'languages':['all'],'purchase_type':0,'review_type':review_type,
           'num_per_page':100,'date_range_start':row['window_start'],'date_range_end':row['window_end'],'filter_offtopic_activity':True}
    if cursor is not None:query['cursor']=cursor
    return query

def page_info(receipt,path,kind,page,cached):
    data=(receipt.get('response') or {}).get('response') or {};rv=data.get('reviews')
    return {'app_id':receipt['query']['appid'],'page_kind':kind,'page_index':page,'request_cursor':receipt['query'].get('cursor'),
            'response_cursor':data.get('cursor'),'http_status':receipt.get('http_status'),'fetched_at_utc':receipt.get('fetched_at_utc'),
            'total_matching':integer(data.get('total_matching')),'raw_reviews_returned':len(rv) if isinstance(rv,list) else None,
            'receipt_file':str(path.relative_to(ROOT)),'cache_reused':cached,'response_sha256':receipt.get('full_response_sha256')}

def review_row(review,row,page,receipt,path):
    rid=review.get('recommendationid');author=review.get('author') or {}
    created=integer(review.get('timestamp_created'));updated=integer(review.get('timestamp_updated'))
    play=integer(author.get('playtime_at_review'));start=row['window_start'];end=row['window_end']
    window=created is not None and start<=created<=end;negative=review.get('voted_up') is False
    purchase=review.get('steam_purchase') is True;lang=review.get('language') in LANGUAGES
    stable=created is not None and updated is not None and created<=updated<=end
    return {'app_id':int(row['app_id']),'recommendationid':str(rid) if rid is not None else None,'language':review.get('language'),
            'review_text':review.get('review'),'timestamp_created':created,'timestamp_updated':updated,
            'author_playtime_at_review_minutes':play,'voted_up':review.get('voted_up'),'steam_purchase':review.get('steam_purchase'),
            'received_for_free':review.get('received_for_free'),'written_during_early_access':review.get('written_during_early_access'),
            'window_protocol_id':PROTOCOL,'window_start':start,'window_end':end,'in_requested_created_window':window,
            'is_negative_explicit':negative,'is_steam_purchase_explicit':purchase,'analysis_language':lang,
            'not_modified_after_week1_end':stable,'created_before_exact_launch':created<int(row['launch_ts']) if created is not None else None,
            'playtime_at_review_missing':play is None,'eligible_trilingual_unmodified':window and negative and purchase and lang and stable,
            'eligible_trilingual_unmodified_with_playtime':window and negative and purchase and lang and stable and play is not None,
            'first_seen_page':page,'fetched_at_utc':receipt.get('fetched_at_utc'),'receipt_file':str(path.relative_to(ROOT)),
            'duplicate_payload_conflict':False,'pain_point_features_computed':False,'training_ready':False}

def count_result(row,receipt,path):
    data=(receipt.get('response') or {}).get('response') or {};s=data.get('query_summary') or {};rv=data.get('reviews')
    counts=[integer(s.get(k)) for k in ['total_reviews','total_positive','total_negative']]
    ok=receipt.get('http_status')==200 and all(v is not None for v in counts)
    reason='ok' if ok else 'http_or_missing_summary_fields'
    if ok and counts[1]+counts[2]!=counts[0]:ok=False;reason='summary_sum_mismatch'
    matching=integer(data.get('total_matching'))
    if ok and matching is not None and matching!=counts[0]:ok=False;reason='summary_index_mismatch'
    timestamp_ok=isinstance(rv,list) and all(integer(r.get('timestamp_created')) is not None and row['window_start']<=r['timestamp_created']<=row['window_end'] for r in rv)
    if counts[0]==0 and (rv is None or rv==[]):timestamp_ok=True
    if ok and counts[0]>0 and not rv:timestamp_ok=False
    if ok and not timestamp_ok:ok=False;reason='returned_timestamp_outside_window_or_missing_positive_sample'
    result={k:row.get(k) for k in ['app_id','name','launch_ts','canonical_launch_basis','canonical_launch_utc_date','canonical_launch_year','official_app_type_code','official_price_status_current','source_conditionally_bracketed_target_available']}
    result.update({'canonical_launch_ts':int(row['launch_ts']),'window_protocol_id':PROTOCOL,'window_start':row['window_start'],'window_end':row['window_end'],
                   'window_seconds':604800,'purchase_type':0,'purchase_basis':'steam','languages':'all','filter_offtopic_activity':True,
                   'window_query_success':ok,'window_total_reviews':counts[0] if ok else None,'window_total_positive':counts[1] if ok else None,
                   'window_total_negative':counts[2] if ok else None,'approval_rate':counts[1]/counts[0] if ok and counts[0]>0 else None,
                   'validation_status':reason,'summary_breakdown_verified':ok,'returned_timestamp_window_check':timestamp_ok,
                   'fetched_at_utc':receipt.get('fetched_at_utc'),'http_status':receipt.get('http_status'),'response_receipt':str(path.relative_to(ROOT)),
                   'full_response_sha256':receipt.get('full_response_sha256'),'attempt_count':len(receipt.get('attempts',[])),
                   'retrospective_surviving_reviews':True,'frozen_at_day7_snapshot':False,'first_paid_instant_verified':False,
                   'prelaunch_segment_seconds':int(row['launch_ts'])-row['window_start'],
                   'returned_sample_prelaunch_flag':any(r.get('timestamp_created',int(row['launch_ts']))<int(row['launch_ts']) for r in (rv or [])),
                   'prelaunch_segment_count':0 if ok and counts[0]==0 else None,
                   'prelaunch_segment_check_status':'zero_proven_by_entire_window' if ok and counts[0]==0 else 'not_independently_counted',
                   'cache_source':'new_full_collection','training_ready':False})
    return result

def features(row,counts,unique,pages,indices,stop,invalid_ids=0,duplicates=0,conflicts=0,error=False,method='negative_filter_pagination'):
    rv=list(unique.values());valid=[r for r in rv if r['in_requested_created_window'] and r['is_negative_explicit'] and r['is_steam_purchase_explicit']]
    eligible=[r for r in valid if r['eligible_trilingual_unmodified'] and not r['duplicate_payload_conflict']]
    timed=[r for r in eligible if r['eligible_trilingual_unmodified_with_playtime']];times=[r['author_playtime_at_review_minutes'] for r in timed]
    initial=counts.get('window_total_negative');stable=len(set(indices))==1 if indices else False;indexed=indices[0] if stable else None
    if initial==0:complete=None;status='not_applicable_no_negative_reviews';indexed=None
    else:
        complete=not error and stable and indexed==len(rv)==len(valid) and invalid_ids==0 and conflicts==0
        status='partial_observed_retrieval' if not complete else ('available_for_retrieved_eligible_reviews' if times else ('missing_playtime_at_review' if eligible else 'not_applicable_no_unmodified_trilingual_negatives'))
    if counts.get('window_query_success') is not True:status='missing_firstweek_counts';complete=False
    summary={'app_id':int(row['app_id']),'name':row['name'],'window_protocol_id':PROTOCOL,'window_start':row['window_start'],'window_end':row['window_end'],
             'negative_index_count_from_summary':initial,'negative_query_performed':any(p['page_kind']=='negative' for p in pages),
             'negative_index_count_during_fetch':indexed,'index_count_stable_across_pages':stable if initial else None,
             'index_count_difference_from_initial_summary':indexed-initial if indexed is not None and initial is not None else None,
             'negative_summary_index_consistent':indexed==initial if indexed is not None else initial==0,
             'negative_reviews_retrieved_unique':len(rv),'negative_reviews_valid_window_purchase_sentiment':len(valid),
             'negative_retrieval_complete':complete,'pagination_stop_reason':stop,'negative_collection_method':method,'page_count':len(pages),
             'duplicate_review_ids_seen':duplicates,'duplicate_payload_conflicts':conflicts,'missing_recommendation_ids':invalid_ids,
             'out_of_window_reviews':sum(not r['in_requested_created_window'] for r in rv),
             'not_explicit_negative_reviews':sum(not r['is_negative_explicit'] for r in rv),
             'not_explicit_steam_purchase_reviews':sum(not r['is_steam_purchase_explicit'] for r in rv),
             'trilingual_negative_reviews_retrieved':sum(r['analysis_language'] for r in valid),
             'trilingual_negative_reviews_not_modified_after_week1':len(eligible),'eligible_negative_reviews_with_playtime':len(timed),
             'eligible_negative_reviews_missing_playtime':len(eligible)-len(timed),
             'negative_playtime_at_review_median_minutes':statistics.median(times) if times else None,
             'negative_playtime_at_review_median_hours':statistics.median(times)/60 if times else None,
             'negative_under_2h_count':sum(t<120 for t in times) if times else None,
             'negative_under_2h_fraction':sum(t<120 for t in times)/len(times) if times else None,
             'negative_playtime_feature_status':status,'pain_point_features_computed':False,'training_ready':False}
    return summary

def collect_game(row,throttle):
    appid=int(row['app_id']);state_key=str(row.get('window_id') or appid)
    if not state_key or '..' in state_key or any(not(ch.isalnum() or ch in '_.-') for ch in state_key):raise ValueError('Unsafe state/window identifier')
    file=STATES/f'{state_key}.json'
    if file.exists():
        state=json.loads(file.read_text());return state['counts'],state['summary']
    receipt,path,cached=fetch(payload(row),throttle);pages=[page_info(receipt,path,'all',0,cached)]
    counts=count_result(row,receipt,path);data=(receipt.get('response') or {}).get('response') or {};all_reviews=data.get('reviews') or []
    unique={};indices=[];stop='summary_failed';invalid=duplicates=conflicts=0;error=False;method='negative_filter_pagination'
    def add(reviews,page,rec,rawpath,keep_only_explicit_negative=False):
        nonlocal invalid,duplicates,conflicts
        for review in reviews:
            if keep_only_explicit_negative and review.get('voted_up') is not False:continue
            r=review_row(review,row,page,rec,rawpath);rid=r['recommendationid']
            if not rid:invalid+=1;continue
            if rid in unique:
                duplicates+=1
                if any(unique[rid][k]!=r[k] for k in ['review_text','timestamp_created','timestamp_updated','author_playtime_at_review_minutes','voted_up']):
                    conflicts+=1;unique[rid]['duplicate_payload_conflict']=True;unique[rid]['eligible_trilingual_unmodified']=False;unique[rid]['eligible_trilingual_unmodified_with_playtime']=False
            else:unique[rid]=r
    if counts['window_query_success']:
        negative=counts['window_total_negative'];total=counts['window_total_reviews']
        if negative==0:stop='not_applicable_no_negative_reviews';method='explicit_summary_zero'
        elif len(all_reviews)==total and len({str(r.get('recommendationid')) for r in all_reviews})==total:
            add(all_reviews,0,receipt,path,True);indices=[negative];stop='complete_all_sentiment_page';method='complete_all_sentiment_page'
            if len(unique)!=negative:error=True;stop='all_sentiment_negative_count_mismatch'
        else:
            cursor=None;seen=set();page=0
            while True:
                rec,rawpath,reused=fetch(payload(row,2,cursor),throttle);pages.append(page_info(rec,rawpath,'negative',page,reused))
                dat=(rec.get('response') or {}).get('response') or {};rv=dat.get('reviews');matching=integer(dat.get('total_matching'))
                if matching is not None:indices.append(matching)
                if rec.get('http_status')!=200:error=True;stop='http_error';break
                if not isinstance(rv,list):error=True;stop='missing_reviews_field';break
                add(rv,page,rec,rawpath)
                if matching is not None and len(unique)>=matching:stop='reached_explicit_index_total';break
                nxt=dat.get('cursor')
                if not rv:stop='empty_page_before_index_total';error=True;break
                if not nxt or nxt==cursor or nxt in seen:stop='cursor_exhausted_or_repeated';error=True;break
                seen.add(nxt);cursor=nxt;page+=1
    summary=features(row,counts,unique,pages,indices,stop,invalid,duplicates,conflicts,error,method)
    state={'counts':counts,'summary':summary,'pages':pages,'reviews':list(unique.values()),'completed_at_utc':now()}
    atomic_json(file,state);return counts,summary

def reuse_old(queue):
    oldcounts={int(r['app_id']):typed(r) for r in read_csv(OLD/'history_firstweek_calendar_run/initial_200_calendar_review_counts.csv')}
    oldfeatures={int(r['app_id']):typed(r) for r in read_csv(OLD/'negative_features_v1/negative_game_features.csv')}
    for row in queue:
        appid=int(row['app_id']);file=STATES/f'{appid}.json'
        if file.exists() or appid not in oldcounts:continue
        counts=oldcounts[appid];assert counts['window_start']==row['window_start'] and counts['window_end']==row['window_end']
        counts['cache_source']='frozen_initial_200';counts['approval_rate']=counts['window_total_positive']/counts['window_total_reviews'] if counts['window_total_reviews'] else None
        counts['response_receipt']='fullscale_work/launch/history_firstweek_calendar_run/'+str(counts['response_receipt'])
        f=oldfeatures[appid];f['negative_index_count_from_summary']=f.pop('negative_index_count_from_200_summary')
        f['negative_summary_index_consistent']=f['index_count_difference_from_initial_summary'] in (0,None)
        f['negative_collection_method']='frozen_initial_200_negative_corpus'
        oldstate=OLD/'negative_features_v1/game_state'/f'{appid}.json'
        if oldstate.exists():
            state=json.loads(oldstate.read_text());rv=state['reviews'];pages=state['pages']
            for r in rv:r['receipt_file']='fullscale_work/launch/negative_features_v1/'+r['receipt_file']
            for p in pages:p['page_kind']='negative';p['receipt_file']='fullscale_work/launch/negative_features_v1/'+p['receipt_file']
        else:rv=[];pages=[]
        atomic_json(file,{'counts':counts,'summary':f,'reviews':rv,'pages':pages,'reused_frozen_source':str(oldstate.relative_to(ROOT)),'completed_at_utc':now()})

def export_checkpoint(done,features_done,throttle,total,final=False):
    counts=sorted(done.values(),key=lambda r:int(r['app_id']));fs=sorted(features_done.values(),key=lambda r:int(r['app_id']))
    atomic_csv(OUT/'firstweek_counts.csv',counts);atomic_csv(OUT/'negative_game_features.csv',fs)
    progress={'queue_rows':total,'completed_games':len(done),'pending_games':total-len(done),
              'successful_count_games':sum(r['window_query_success'] is True for r in counts),'count_statuses':dict(collections.Counter(r['validation_status'] for r in counts)),
              'positive_firstweek_games':sum((r.get('window_total_reviews') or 0)>0 for r in counts),
              'explicit_zero_firstweek_games':sum(r['window_query_success'] is True and r.get('window_total_reviews')==0 for r in counts),
              'games_with_negative_reviews':sum((r.get('window_total_negative') or 0)>0 for r in counts),
              'negative_index_total':sum(r.get('window_total_negative') or 0 for r in counts),
              'complete_negative_games':sum(r['negative_retrieval_complete'] is True for r in fs),
              'partial_negative_games':sum(r['negative_retrieval_complete'] is False and (r.get('negative_index_count_from_summary') or 0)>0 for r in fs),
              'negative_reviews_retrieved':sum(r['negative_reviews_retrieved_unique'] for r in fs),
              'stable_trilingual_reviews':sum(r['trilingual_negative_reviews_not_modified_after_week1'] for r in fs),
              'games_with_playtime_features':sum(r['negative_playtime_at_review_median_minutes'] is not None for r in fs),
              'updated_at_utc':now(),'queue_finished':len(done)==total,'final_export':final,**throttle.summary()}
    atomic_json(OUT/'progress.json',progress);print(json.dumps(progress),flush=True)
    if final:
        tmp=OUT/'negative_reviews_all_languages.jsonl.tmp';n=0
        with tmp.open('w',encoding='utf-8') as f:
            for appid in sorted(done):
                state=json.loads((STATES/f'{appid}.json').read_text())
                for r in state['reviews']:f.write(json.dumps(r,ensure_ascii=False)+'\n');n+=1
        tmp.replace(OUT/'negative_reviews_all_languages.jsonl');assert n==progress['negative_reviews_retrieved']
        atomic_json(OUT/'completion.json',progress)
    return progress

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');parser.add_argument('--rate',type=float,default=4.0);parser.add_argument('--workers',type=int,default=16);parser.add_argument('--limit',type=int);parser.add_argument('--export-only',action='store_true')
    args=parser.parse_args()
    execution_lock=None
    if args.execute or args.export_only:
        execution_lock=(OUT/'primary_execution.lock').open('a+')
        try:fcntl.flock(execution_lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Another primary collection/export process already owns the execution lock')
    queue=read_csv(QUEUE)
    priority={int(r['app_id']) for r in read_csv(TARGET) if r['official_is_game']=='True' and r['official_known_ea_exit_without_earlier_anchor']=='False'}
    for row in queue:
        row['app_id']=int(row['app_id']);row['launch_ts']=int(row['launch_ts']);row['window_start']=row['launch_ts']//86400*86400;row['window_end']=row['window_start']+604799
    queue.sort(key=lambda r:(r['app_id'] not in priority,int(r['app_id'])))
    plan={'created_at_utc':now(),'queue_file':str(QUEUE.relative_to(ROOT)),'queue_sha256':sha(QUEUE),'rows':len(queue),'priority_target_file':str(TARGET.relative_to(ROOT)),
          'priority_target_sha256':sha(TARGET),'priority_query_games':sum(r['app_id'] in priority for r in queue),'window_protocol_id':PROTOCOL,
          'rate_requests_per_second':args.rate,'max_workers':args.workers,'summary_num_per_page':100,'negative_num_per_page':100,
          'purchase_type':0,'review_type_all':0,'review_type_negative':2,'filter':1,'languages':['all'],'filter_offtopic_activity':True,
          'analysis_languages':sorted(LANGUAGES),'unknowns_are_not_zero':True,'retrospective_survivorship_caveat':True,
          'first_paid_instant_verified':False,'conditional_target_clock_verified':False,'strict_original_training_ready':False,
          'existing_200_counts_sha256':sha(OLD/'history_firstweek_calendar_run/initial_200_calendar_review_counts.csv'),
          'official_docs_url':'https://partner.steamgames.com/doc/webapi/IUserReviewsService','protobuf_schema_source':'https://github.com/SteamDatabase/Protobufs/blob/master/webui/service_userreviews.proto'}
    if not (OUT/'collection_plan.json').exists():atomic_json(OUT/'collection_plan.json',plan);atomic_csv(OUT/'fixed_queue.csv',queue)
    else:assert json.loads((OUT/'collection_plan.json').read_text())['queue_sha256']==plan['queue_sha256']
    if not args.execute and not args.export_only:print(json.dumps(plan,ensure_ascii=False,indent=2));return
    reuse_old(queue);done={};fs={};todo=[];throttle=Throttle(args.rate)
    for row in queue:
        file=STATES/f"{row['app_id']}.json"
        if file.exists():
            state=json.loads(file.read_text());done[row['app_id']]=state['counts'];fs[row['app_id']]=state['summary']
        else:todo.append(row)
    export_checkpoint(done,fs,throttle,len(queue))
    if args.export_only:export_checkpoint(done,fs,throttle,len(queue),True);return
    if args.limit is not None:todo=todo[:args.limit]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(collect_game,row,throttle):row for row in todo}
        for future in concurrent.futures.as_completed(futures):
            row=futures[future]
            try:c,f=future.result()
            except Exception as exc:
                atomic_json(OUT/f"worker_error_{row['app_id']}.json",{'app_id':row['app_id'],'error':repr(exc),'at_utc':now()});print(f'WORKER_ERROR {row["app_id"]} {exc!r}',flush=True);continue
            done[row['app_id']]=c;fs[row['app_id']]=f
            if len(done)%250==0:export_checkpoint(done,fs,throttle,len(queue))
    export_checkpoint(done,fs,throttle,len(queue),True)

if __name__=='__main__':main()
