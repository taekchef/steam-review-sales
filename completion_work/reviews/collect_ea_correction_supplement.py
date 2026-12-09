#!/usr/bin/env python3
"""Append games whose planned EA-exit field caused a false exclusion.

The original 14,929-game queue and plan stay frozen. This supplementary queue is
derived from the target team's audited metadata, using the unchanged official
launch timestamp. It must run after the original network collector is finished.
"""
import argparse,concurrent.futures,csv,json,shutil
from pathlib import Path
import collect_full_reviews as core

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent.parent
SOURCE=ROOT/'completion_work/targets/all_history_game_targets.csv'
CATALOG=ROOT/'fullscale_work/launch/history_firstweek_queue/all_history_catalog_with_query_status.csv'
QUEUE=OUT/'ea_correction_supplement_queue.csv'

def prepare():
    if QUEUE.exists():return core.read_csv(QUEUE)
    targets=[r for r in core.read_csv(SOURCE) if r['planned_ea_exit_false_positive_corrected']=='True']
    catalog={r['app_id']:r for r in core.read_csv(CATALOG)}
    original={r['app_id'] for r in core.read_csv(OUT/'fixed_queue.csv')}
    rows=[]
    for t in targets:
        assert t['app_id'] not in original
        r=dict(catalog[t['app_id']]);assert r['official_app_type_code']=='0'
        assert int(r['launch_ts'])==int(t['canonical_launch_ts'])
        r.update({'original_query_hold_reasons':r['query_hold_reasons'],'query_hold_reasons':'','query_anchor_eligible':True,
                  'planned_ea_exit_false_positive_corrected':True,'official_currently_in_early_access':t['official_currently_in_early_access'],
                  'official_release_from_early_access_ts':t['official_release_from_early_access_ts'],'official_anchor_raw_receipt':t['official_anchor_raw_receipt'],
                  'source_conditionally_bracketed_target_available':t['auxiliary_interval_analysis_candidate'],
                  'full_queue_intended_inclusion_probability':1,'supplement_basis':'official_currently_in_EA_means_release_from_EA_field_is_not_observed_exit',
                  'window_start':int(t['window_start']),'window_end':int(t['window_end'])})
        assert r['window_start']==int(r['launch_ts'])//86400*86400 and r['window_end']==r['window_start']+604799
        rows.append(r)
    core.atomic_csv(QUEUE,rows)
    core.atomic_csv(OUT/'ea_correction_source_snapshot.csv',targets)
    core.atomic_json(OUT/'ea_correction_supplement_plan.json',{
        'prepared_at_utc':core.now(),'additional_games':len(rows),'original_queue_games':len(original),
        'final_intended_games':len(original)+len(rows),'target_eligible_additional_games':sum(r['source_conditionally_bracketed_target_available']=='True' for r in rows),
        'source_path':str(SOURCE.relative_to(ROOT)),'source_sha256':core.sha(SOURCE),
        'source_snapshot_sha256':core.sha(OUT/'ea_correction_source_snapshot.csv'),
        'original_queue_sha256':core.sha(OUT/'fixed_queue.csv'),'supplement_queue_sha256':core.sha(QUEUE),
        'changed_launch_dates':0,'strict_first_paid_launch_verification_added':False,
        'reason':'Current official in_early_access flag contradicts interpreting a release_from_early_access timestamp as an already observed exit.'})
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--export-only',action='store_true');args=p.parse_args()
    extra=prepare()
    if not args.execute and not args.export_only:print((OUT/'ea_correction_supplement_plan.json').read_text());return
    main_done=json.loads((OUT/'completion.json').read_text())
    if not main_done.get('queue_finished'):raise RuntimeError('Original full queue is still running; wait before making more Steam requests.')
    if not (OUT/'original_queue_completion.json').exists():shutil.copyfile(OUT/'completion.json',OUT/'original_queue_completion.json')
    for r in extra:
        r['app_id']=int(r['app_id']);r['launch_ts']=int(r['launch_ts']);r['window_start']=int(r['window_start']);r['window_end']=int(r['window_end'])
    throttle=core.Throttle(4)
    if not args.export_only:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            futures=[pool.submit(core.collect_game,r,throttle) for r in extra]
            for future in concurrent.futures.as_completed(futures):future.result()
    original=core.read_csv(OUT/'fixed_queue.csv');combined=original+extra
    assert len(combined)==len({int(r['app_id']) for r in combined})
    core.atomic_csv(OUT/'final_queue.csv',combined)
    done={};features={}
    for r in combined:
        appid=int(r['app_id']);state=json.loads((OUT/'game_state'/f'{appid}.json').read_text())
        done[appid]=state['counts'];features[appid]=state['summary']
    summary=core.export_checkpoint(done,features,throttle,len(combined),True)
    summary.update({'original_queue_games':len(original),'ea_correction_supplement_games':len(extra),
                    'original_queue_completion_file':'original_queue_completion.json',
                    'original_network_execution_stats':json.loads((OUT/'original_queue_completion.json').read_text()),
                    'supplement_execution_stats':throttle.summary(),'queue_source':'final_queue.csv'})
    core.atomic_json(OUT/'completion.json',summary);core.atomic_json(OUT/'progress.json',summary)
    core.atomic_json(OUT/'ea_correction_supplement_completion.json',{'completed_at_utc':core.now(),'games':len(extra),**throttle.summary()})

if __name__=='__main__':main()
