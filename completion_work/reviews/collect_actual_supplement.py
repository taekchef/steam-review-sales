#!/usr/bin/env python3
"""Same-round firstweek inputs for fifteen actual-income games plus 911 sensitivity.

Nine windows are reused from the main collection. Seven additional games remain
in this separate directory and are not added to the 15,161 historical frame.
"""
import argparse,concurrent.futures,datetime as dt,json,shutil,subprocess,sys
from pathlib import Path
import collect_full_reviews as core

BASE=Path(__file__).resolve().parent;ROOT=BASE.parent.parent
OUT=BASE/'actual_supplement';SOURCE=ROOT/'completion_work/legacy_recovered/income15.csv'
for p in [OUT,OUT/'raw',OUT/'game_state']:p.mkdir(exist_ok=True)

def prepare():
    path=OUT/'fixed_queue.csv'
    if path.exists():return core.read_csv(path)
    income=core.read_csv(SOURCE);assert len(income)==15
    main={r['app_id']:r for r in core.read_csv(BASE/'fixed_queue.csv')}
    verified={str(r['app_id']):r for r in json.loads((BASE/'actual_store_date_verification.json').read_text())['sources']}
    income.append({'app_id':'503560','name':'911 Operator','first_paid_release_date':'2017-02-24'})
    result=[]
    for source in income:
        appid=source['app_id'];date=source['first_paid_release_date'];start=int(dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc).timestamp())
        if appid in main:
            row=dict(main[appid]);assert row['canonical_launch_utc_date']==date
            row['reuse_main_current_window']=True;row['launch_timestamp_is_midnight_proxy']=False
        else:
            assert verified[appid]['first_public_steam_date']==date
            row={'app_id':appid,'name':source['name'],'launch_ts':start,'canonical_launch_basis':'official_store_calendar_date_only_utc_window',
                 'canonical_launch_utc_date':date,'canonical_launch_year':date[:4],'official_app_type_code':'',
                 'official_price_status_current':'not_queried_in_this_supplement','source_conditionally_bracketed_target_available':False,
                 'reuse_main_current_window':False,'launch_timestamp_is_midnight_proxy':True,
                 'official_calendar_source_url':verified[appid]['url'],'official_calendar_source_web_ref':verified[appid]['web_ref']}
        row.update({'window_start':start,'window_end':start+604799,'analysis_frame':'actual_income_current_snapshot' if appid!='503560' else 'actual_911_exploratory',
                    'counts_protocol_note':'current surviving all-language firstweek Steam-purchase index plus stable English/Simplified/Traditional Chinese negative text and playtime',
                    'first_paid_date_universally_verified':False,
                    'earlier_paid_alpha_scope_uncertain':appid=='503560' or str(source.get('earlier_external_paid_access_known')).lower()=='true'})
        result.append(row)
    core.atomic_csv(path,result);shutil.copyfile(SOURCE,OUT/'income15_legacy_source_snapshot.csv');shutil.copyfile(BASE/'actual_store_date_verification.json',OUT/'official_calendar_verification.json')
    core.atomic_json(OUT/'collection_plan.json',{'created_at_utc':core.now(),'records':len(result),'income_records':15,'exploratory_911_records':1,
                   'reused_main_current_windows':sum(r['reuse_main_current_window'] for r in result),'new_games':sum(not r['reuse_main_current_window'] for r in result),
                   'source_income_sha256':core.sha(SOURCE),'fixed_queue_sha256':core.sha(path),'no_main_frame_count_change':True,
                   'window_protocol_id':core.PROTOCOL,'target_protocol_changed':False,'review_inputs_differ_from_legacy_stable_all_sentiment_subsets':True,
                   'maximum_requests_per_second':4,'max_workers':8})
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--export-only',action='store_true');args=p.parse_args();rows=prepare()
    if not args.execute and not args.export_only:print((OUT/'collection_plan.json').read_text());return
    if not json.loads((BASE/'completion.json').read_text())['queue_finished']:raise RuntimeError('Do not overlap extra requests with the main collection.')
    core.OUT=OUT;core.RAW=OUT/'raw';core.STATES=OUT/'game_state'
    new=[]
    for row in rows:
        row['app_id']=int(row['app_id']);row['launch_ts']=int(row['launch_ts']);row['window_start']=int(row['window_start']);row['window_end']=int(row['window_end'])
        if str(row['reuse_main_current_window']).lower()=='true':
            source=BASE/'game_state'/f"{row['app_id']}.json";state=json.loads(source.read_text())
            assert state['counts']['window_start']==row['window_start'] and state['counts']['window_end']==row['window_end']
            target=OUT/'game_state'/source.name
            if not target.exists():shutil.copyfile(source,target)
        else:new.append(row)
    throttle=core.Throttle(4)
    if not args.export_only:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures=[pool.submit(core.collect_game,row,throttle) for row in new]
            for f in concurrent.futures.as_completed(futures):f.result()
    counts=[];features=[];corpus=[];pages=[]
    for row in rows:
        path=OUT/'game_state'/f"{row['app_id']}.json";state=core.add_pain_text_availability(json.loads(path.read_text()))
        common={k:row[k] for k in ['analysis_frame','counts_protocol_note','launch_timestamp_is_midnight_proxy','reuse_main_current_window','earlier_paid_alpha_scope_uncertain']}
        state['counts'].update(common);state['summary'].update(common)
        if str(row['launch_timestamp_is_midnight_proxy']).lower()=='true':
            state['counts'].update({'prelaunch_segment_seconds':None,'returned_sample_prelaunch_flag':None,'prelaunch_segment_count':None,
                                   'prelaunch_segment_check_status':'exact_launch_instant_unknown_calendar_date_anchor'})
            for r in state['reviews']:r['created_before_exact_launch']=None
        for r in state['reviews']:r['analysis_frame']=row['analysis_frame']
        core.atomic_json(path,state);counts.append(state['counts']);features.append(state['summary']);corpus.extend(state['reviews']);pages.extend(state['pages'])
    core.atomic_csv(OUT/'firstweek_counts.csv',counts);core.atomic_csv(OUT/'negative_game_features.csv',features);core.atomic_csv(OUT/'pagination_receipts.csv',pages)
    with (OUT/'negative_reviews_all_languages.jsonl').open('w',encoding='utf-8') as f:
        for r in corpus:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    summary={'completed_at_utc':core.now(),'queue_finished':True,'records':len(rows),'distinct_appids':len({r['app_id'] for r in rows}),
             'count_success':sum(r['window_query_success'] is True for r in counts),'negative_records':len(corpus),
             'complete_negative_games':sum(r['negative_retrieval_complete'] is True for r in features),
             'partial_negative_games':sum(r['negative_retrieval_complete'] is False for r in features),
             'stable_trilingual_negative_records':sum(r['eligible_trilingual_unmodified'] for r in corpus),
             'eligible_nonempty_pain_texts':sum(r['eligible_nonempty_pain_text'] for r in corpus),
             'eligible_pain_text_missing_or_blank':sum(r['eligible_trilingual_unmodified'] and not r['review_text_nonempty'] for r in corpus),
             'playtime_available_games':sum(r['negative_playtime_at_review_median_minutes'] is not None for r in features),
             'input_protocol':'current_all_firstweek_counts_plus_stable_trilingual_negative_features',
             'no_main_history_frame_count_change':True,'strict_original_training_ready':False,**throttle.summary()}
    core.atomic_json(OUT/'completion.json',summary);print(json.dumps(summary,indent=2))
    if args.execute and not args.export_only:
        core.atomic_json(OUT/'initial_network_execution_stats.json',throttle.summary())
        subprocess.run([sys.executable,str(BASE/'verify_index_gaps.py'),'--execute','--directory','actual_supplement'],cwd=ROOT,check=True)
        subprocess.run([sys.executable,str(__file__),'--export-only'],cwd=ROOT,check=True)
        core.atomic_json(OUT/'final_export_ready.json',{'ready_at_utc':core.now(),'full_frame_export_complete':True,'bounded_gap_verification_complete':True,'independent_qa_file':'independent_recompute_qa.json'})
        subprocess.run([sys.executable,str(BASE/'collect_external_net_supplement.py'),'--execute'],cwd=ROOT,check=True)
if __name__=='__main__':main()
