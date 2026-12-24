#!/usr/bin/env python3
"""Query every declared provider-anchor date scenario, using window IDs.

Different windows of one app are repeated measurements, never independent games.
The official-calendar main frame is not changed by these additional scenarios.
"""
import argparse,concurrent.futures,json,shutil,subprocess,sys
from pathlib import Path
import collect_full_reviews as core

BASE=Path(__file__).resolve().parent;ROOT=BASE.parent.parent
OUT=BASE/'provider_supplement'
SOURCE=ROOT/'completion_work/targets/provider_anchor_supplement/provider_supplement_windows.csv'
PROTOCOL='provider_firstReleaseDate_utc_calendar_day1_to_day7_v1'
for p in [OUT,OUT/'raw',OUT/'game_state']:p.mkdir(exist_ok=True)

def prepare():
    q=OUT/'fixed_queue.csv'
    if not q.exists():shutil.copyfile(SOURCE,q)
    rows=core.read_csv(q)
    assert len(rows)==len({r['window_id'] for r in rows})
    for r in rows:
        assert r['window_protocol_id']==PROTOCOL and int(r['window_end'])-int(r['window_start'])==604799
        assert int(r['launch_ts'])//86400*86400==int(r['window_start'])
    plan={'prepared_at_utc':core.now(),'windows':len(rows),'distinct_games':len({r['app_id'] for r in rows}),
          'source_path':str(SOURCE.relative_to(ROOT)),'source_sha256':core.sha(SOURCE),'fixed_queue_sha256':core.sha(q),
          'window_protocol_id':PROTOCOL,'not_independent_samples_per_window':True,'official_frame_unchanged':True,
          'provider_dates_are_hypotheses_not_verified_launch_dates':True,'exact_launch_instants_unknown':True,
          'maximum_requests_per_second':4,'workers':8}
    if not (OUT/'collection_plan.json').exists():core.atomic_json(OUT/'collection_plan.json',plan)
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--export-only',action='store_true');args=p.parse_args();rows=prepare()
    if not args.execute and not args.export_only:print((OUT/'collection_plan.json').read_text());return
    if not json.loads((BASE/'completion.json').read_text())['queue_finished']:raise RuntimeError('Do not overlap with the original full queue.')
    core.OUT=OUT;core.RAW=OUT/'raw';core.STATES=OUT/'game_state';core.PROTOCOL=PROTOCOL
    for r in rows:
        r['app_id']=int(r['app_id']);r['launch_ts']=int(r['launch_ts']);r['window_start']=int(r['window_start']);r['window_end']=int(r['window_end'])
        r['canonical_launch_basis']='provider_firstReleaseDate_calendar_hypothesis'
        r['canonical_launch_utc_date']=r['anchor_date_utc'];r['canonical_launch_year']=r['anchor_date_utc'][:4]
        r['official_app_type_code']='0' if r['official_is_game']=='True' else ''
        r['official_price_status_current']='not_inferred_from_historical_price'
        r['source_conditionally_bracketed_target_available']=r['conditional_target_available']
    throttle=core.Throttle(4)
    if not args.export_only:
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures=[pool.submit(core.collect_game,row,throttle) for row in rows]
            for future in concurrent.futures.as_completed(futures):future.result()
    counts=[];features=[];pages=[];returned=stable=0
    with (OUT/'negative_reviews_all_languages.jsonl').open('w',encoding='utf-8') as stream:
        for row in rows:
            file=OUT/'game_state'/f"{row['window_id']}.json";state=core.add_pain_text_availability(json.loads(file.read_text()))
            common={k:row[k] for k in ['window_id','anchor_date_utc','date_scenario_labels','provider_precision_anchor_center',
                    'provider_precision_anchor_earliest','provider_precision_anchor_latest','provider_printed_quantum_ms',
                    'provider_anchor_numeric_source','provider_anchor_source_precision','provider_rounding_guard_assumption',
                    'provider_initial_sensitivity_candidate','provider_sensitivity_exclusion_reasons']}
            common.update({'analysis_frame':'provider_anchor_sensitivity','provider_anchor_is_official':False,'launch_timestamp_is_midnight_proxy':True})
            state['counts'].update(common);state['summary'].update(common)
            state['counts'].update({'prelaunch_segment_seconds':None,'returned_sample_prelaunch_flag':None,'prelaunch_segment_count':None,
                                    'prelaunch_segment_check_status':'exact_launch_instant_unknown_provider_calendar_hypothesis'})
            for r in state['reviews']:
                r['window_id']=row['window_id'];r['analysis_frame']='provider_anchor_sensitivity';r['created_before_exact_launch']=None
                stream.write(json.dumps(r,ensure_ascii=False)+'\n');returned+=1;stable+=r['eligible_trilingual_unmodified']
            for r in state['pages']:r['window_id']=row['window_id']
            core.atomic_json(file,state);counts.append(state['counts']);features.append(state['summary']);pages.extend(state['pages'])
    core.atomic_csv(OUT/'firstweek_counts.csv',counts);core.atomic_csv(OUT/'negative_game_features.csv',features);core.atomic_csv(OUT/'pagination_receipts.csv',pages)
    summary={'completed_at_utc':core.now(),'queue_finished':True,'windows':len(rows),'distinct_games':len({r['app_id'] for r in rows}),
             'successful_count_windows':sum(r['window_query_success'] is True for r in counts),'explicit_zero_windows':sum(r['window_query_success'] is True and r['window_total_reviews']==0 for r in counts),
             'negative_records_including_repeated_reviews_across_windows':returned,'stable_trilingual_records_including_repeated_windows':stable,
             'complete_negative_windows':sum(r['negative_retrieval_complete'] is True for r in features),'partial_negative_windows':sum(r['negative_retrieval_complete'] is False for r in features),
             'playtime_available_windows':sum(r['negative_playtime_at_review_median_minutes'] is not None for r in features),
             'eligible_nonempty_pain_texts_including_repeated_windows':sum(r['eligible_nonempty_pain_texts'] for r in features),
             'eligible_pain_text_missing_or_blank_including_repeated_windows':sum(r['eligible_pain_text_missing_or_blank'] for r in features),
             'merge_key':['app_id','window_start','window_end'],'never_count_windows_as_games':True,
             'original_official_frame_unchanged':True,'strict_original_training_ready':False,**throttle.summary()}
    core.atomic_json(OUT/'completion.json',summary);print(json.dumps(summary,indent=2))
    if args.execute and not args.export_only:
        core.atomic_json(OUT/'initial_network_execution_stats.json',throttle.summary())
        subprocess.run([sys.executable,str(BASE/'verify_index_gaps.py'),'--execute','--directory','provider_supplement'],cwd=ROOT,check=True)
        subprocess.run([sys.executable,str(__file__),'--export-only'],cwd=ROOT,check=True)
        core.atomic_json(OUT/'final_export_ready.json',{'ready_at_utc':core.now(),'full_frame_export_complete':True,'bounded_gap_verification_complete':True,'independent_qa_file':'independent_recompute_qa.json'})
if __name__=='__main__':main()
