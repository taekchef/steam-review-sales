#!/usr/bin/env python3
"""Current firstweek inputs for three locked independent net-sales cases.

These records are external case predictions only, not training rows or a basis
for asserting average improvement. Their sales targets are owned by the target
audit module; this file obtains only matching review inputs.
"""
import argparse,concurrent.futures,datetime as dt,json,subprocess,sys
from pathlib import Path
import collect_full_reviews as core
BASE=Path(__file__).resolve().parent;ROOT=BASE.parent.parent;OUT=BASE/'external_net_supplement'
CASES=[(3829280,"The Merchant's Eden",'2026-08-12','turn881585715view0'),(3751730,'Loan Shark','2025-08-08','turn881585715view1'),(1730540,'Alchemistry','2022-03-07','turn881585715view2')]
for p in [OUT,OUT/'raw',OUT/'game_state']:p.mkdir(exist_ok=True)
def prepare():
    q=OUT/'fixed_queue.csv'
    if q.exists():return core.read_csv(q)
    rows=[]
    for appid,name,date,ref in CASES:
        start=int(dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc).timestamp())
        rows.append({'app_id':appid,'name':name,'launch_ts':start,'canonical_launch_basis':'locked_external_case_official_store_calendar_date',
                     'canonical_launch_utc_date':date,'canonical_launch_year':date[:4],'official_app_type_code':'',
                     'official_price_status_current':'not_queried_in_this_supplement','source_conditionally_bracketed_target_available':False,
                     'window_start':start,'window_end':start+604799,'window_protocol_id':core.PROTOCOL,
                     'analysis_frame':'independent_net_sales_external_cases','excluded_from_training':True,
                     'launch_timestamp_is_midnight_proxy':True,'first_paid_instant_verified':False,
                     'official_calendar_source_url':f'https://store.steampowered.com/app/{appid}/','official_calendar_source_web_ref':ref,
                     'calendar_date_matches_original_locked_case':True,'calendar_verification_date':'2026-12-09'})
    core.atomic_csv(q,rows);core.atomic_json(OUT/'collection_plan.json',{'prepared_at_utc':core.now(),'games':3,
        'fixed_queue_sha256':core.sha(q),'not_in_historical_training_frame':True,'external_case_predictions_only':True,
        'not_a_mean_generalization_test':True,'target_table_expected':'completion_work/qa/external_net_sales_cases.csv',
        'source_sales_figures_not_reestimated_here':True,'rate_requests_per_second':4,'workers':3})
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--export-only',action='store_true');args=p.parse_args();rows=prepare()
    if not args.execute and not args.export_only:print((OUT/'collection_plan.json').read_text());return
    if not json.loads((BASE/'completion.json').read_text())['queue_finished']:raise RuntimeError('Wait for the main queue before extra network work.')
    core.OUT=OUT;core.RAW=OUT/'raw';core.STATES=OUT/'game_state'
    for r in rows:
        for key in ['app_id','launch_ts','window_start','window_end']:r[key]=int(r[key])
    throttle=core.Throttle(4)
    if not args.export_only:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            futures=[pool.submit(core.collect_game,row,throttle) for row in rows]
            for f in concurrent.futures.as_completed(futures):f.result()
    counts=[];features=[];reviews=[];pages=[]
    for row in rows:
        path=OUT/'game_state'/f"{row['app_id']}.json";state=core.add_pain_text_availability(json.loads(path.read_text()))
        for target in [state['counts'],state['summary']]:
            target.update({'analysis_frame':'independent_net_sales_external_cases','excluded_from_training':True,'launch_timestamp_is_midnight_proxy':True})
        state['counts'].update({'prelaunch_segment_seconds':None,'returned_sample_prelaunch_flag':None,'prelaunch_segment_count':None,
                               'prelaunch_segment_check_status':'exact_launch_instant_unknown_official_calendar_date_anchor'})
        for r in state['reviews']:r['analysis_frame']='independent_net_sales_external_cases';r['excluded_from_training']=True;r['created_before_exact_launch']=None
        core.atomic_json(path,state);counts.append(state['counts']);features.append(state['summary']);reviews.extend(state['reviews']);pages.extend(state['pages'])
    core.atomic_csv(OUT/'firstweek_counts.csv',counts);core.atomic_csv(OUT/'negative_game_features.csv',features);core.atomic_csv(OUT/'pagination_receipts.csv',pages)
    with (OUT/'negative_reviews_all_languages.jsonl').open('w',encoding='utf-8') as f:
        for r in reviews:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    summary={'completed_at_utc':core.now(),'queue_finished':True,'games':len(rows),'count_success':sum(r['window_query_success'] is True for r in counts),
             'negative_records':len(reviews),'complete_negative_games':sum(r['negative_retrieval_complete'] is True for r in features),
             'partial_negative_games':sum(r['negative_retrieval_complete'] is False for r in features),
             'eligible_nonempty_pain_texts':sum(r['eligible_nonempty_pain_text'] for r in reviews),
             'eligible_pain_text_missing_or_blank':sum(r['eligible_trilingual_unmodified'] and not r['review_text_nonempty'] for r in reviews),
             'only_external_case_predictions':True,'do_not_add_to_training_or_infer_average_effect':True,**throttle.summary()}
    target=ROOT/'completion_work/qa/external_net_sales_cases.csv'
    if target.exists():summary['target_table_sha256']=core.sha(target)
    core.atomic_json(OUT/'completion.json',summary);print(json.dumps(summary,indent=2))
    if args.execute and not args.export_only:
        core.atomic_json(OUT/'initial_network_execution_stats.json',throttle.summary())
        subprocess.run([sys.executable,str(BASE/'verify_index_gaps.py'),'--execute','--directory','external_net_supplement'],cwd=ROOT,check=True)
        subprocess.run([sys.executable,str(__file__),'--export-only'],cwd=ROOT,check=True)
        core.atomic_json(OUT/'final_export_ready.json',{'ready_at_utc':core.now(),'full_frame_export_complete':True,'bounded_gap_verification_complete':True,'independent_qa_file':'independent_recompute_qa.json'})
if __name__=='__main__':main()
