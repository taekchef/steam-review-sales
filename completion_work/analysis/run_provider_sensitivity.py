#!/usr/bin/env python3
"""Add provider-first-launch hypotheses without duplicating games across dates."""
from __future__ import annotations
import argparse,csv,json,hashlib,os,time
from pathlib import Path
import pandas as pd
import numpy as np
from pain_features import code_text,VERSION,truth
from pain_corpus import nonempty_text,AGGREGATION_VERSION
from input_checks import make_window_lookup,verify_table_windows,assert_matching_window,require_export_ready
from run_interval_research import fit_experiment,truthcol,json_write

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PROTOCOL='provider_firstReleaseDate_utc_calendar_day1_to_day7_v1'

def main():
    run_started=time.perf_counter()
    p=argparse.ArgumentParser();p.add_argument('--reviews',type=Path,default=ROOT/'completion_work/reviews/provider_supplement');p.add_argument('--targets',type=Path,default=ROOT/'completion_work/targets/provider_anchor_supplement');p.add_argument('--main-output',type=Path,default=HERE/'outputs');args=p.parse_args()
    output=args.main_output/'provider_added_inputs';output.mkdir(parents=True,exist_ok=True)
    readiness=require_export_ready(args.reviews)
    json_write(output/'collector_readiness.json',readiness)
    base=pd.read_csv(args.main_output/'interval_analysis_panel.csv')
    for col in ['launch_date','forecast_time','label_bracket_available_time']:base[col]=pd.to_datetime(base[col],utc=True)
    cuts=json.loads((args.main_output/'frozen_calendar_cuts.json').read_text())
    if cuts.get('debug_partial'):raise SystemExit('Cannot extend a partial development experiment')
    test_cut=pd.Timestamp(cuts['test_cut']);val_cut=pd.Timestamp(cuts['validation_cut'])
    counts=pd.read_csv(args.reviews/'firstweek_counts.csv');ng=pd.read_csv(args.reviews/'negative_game_features.csv')
    if counts.window_id.duplicated().any() or ng.window_id.duplicated().any():raise ValueError('Duplicate provider window_id')
    lookup=make_window_lookup(counts,keys=('window_id','app_id'));verify_table_windows(ng,lookup,keys=('window_id','app_id'))
    bywindow={};n_all=0
    with (args.reviews/'negative_reviews_all_languages.jsonl').open() as f,(output/'pain_provider_review_labels.jsonl').open('w') as out:
        for line in f:
            if not line.strip():continue
            r=json.loads(line);n_all+=1
            assert_matching_window(r,lookup,keys=('window_id','app_id'))
            if not truth(r.get('eligible_trilingual_unmodified')):continue
            wid=r['window_id'];key=(wid,int(r['app_id']),int(r['window_start']),int(r['window_end']))
            st=bywindow.setdefault(key,{'window_id':wid,'app_id':key[1],'window_start':key[2],'window_end':key[3],'pain_stable_eligible_n':0,'pain_missing_blank_n':0,'pain_text_n':0,'pain_tech_n':0,'pain_content_n':0})
            st['pain_stable_eligible_n']+=1
            if not nonempty_text(r.get('review_text')):
                st['pain_missing_blank_n']+=1
                continue
            code=code_text(r.get('review_text',''));st['pain_text_n']+=1;st['pain_tech_n']+=int(code['tech_label']);st['pain_content_n']+=int(code['content_label'])
            out.write(json.dumps({'window_id':wid,'app_id':key[1],'recommendationid':str(r['recommendationid']),'text_sha256':hashlib.sha256(str(r.get('review_text','')).encode()).hexdigest(),'dictionary_version':VERSION,**code},ensure_ascii=False)+'\n')
    pain=pd.DataFrame(bywindow.values())
    if pain.empty:raise ValueError('Provider supplement corpus contains no eligible text at all')
    pain['pain_tech_share']=pain.pain_tech_n/pain.pain_text_n;pain['pain_content_share']=pain.pain_content_n/pain.pain_text_n
    pain.to_csv(output/'pain_provider_window_features.csv',index=False)
    added_summaries=[];windows_audits=[]
    for date_case in ['center','earliest','latest']:
        target=pd.read_csv(args.targets/f'provider_{date_case}_targets_analysis.csv')
        # The target file also records its expected review protocol; keep it
        # distinct from the protocol actually returned by the collector.
        if 'review_window_protocol_id' in target:
            target=target.rename(columns={'review_window_protocol_id':'target_expected_review_protocol_id'})
        assert not target.app_id.duplicated().any()
        if set(target.app_id)&set(base.app_id):raise ValueError('Provider-only held games overlap official main games')
        cc=['window_id','app_id','window_protocol_id','window_start','window_end','window_query_success','window_total_reviews','window_total_positive','window_total_negative']
        c=counts[cc].rename(columns={x:'review_'+x for x in cc if x not in ['window_id','app_id']})
        d=target.merge(c,on=['window_id','app_id'],how='left',validate='one_to_one')
        nc=['window_id','app_id','negative_retrieval_complete','negative_summary_index_consistent','trilingual_negative_reviews_not_modified_after_week1','eligible_nonempty_pain_texts','eligible_pain_text_missing_or_blank','negative_playtime_at_review_median_minutes','negative_under_2h_fraction']
        d=d.merge(ng[nc],on=['window_id','app_id'],how='left',validate='one_to_one').merge(pain,on=['window_id','app_id','window_start','window_end'],how='left',validate='one_to_one')
        d['windows_match']=(d.window_protocol_id==PROTOCOL)&(d.review_window_protocol_id==PROTOCOL)&(d.window_start==d.review_window_start)&(d.window_end==d.review_window_end)
        if 'target_expected_review_protocol_id' in d:
            d['windows_match']=d.windows_match&(d.target_expected_review_protocol_id==PROTOCOL)
        d['count_query_success']=truthcol(d,'review_window_query_success')
        d['count_equation_valid']=d.review_window_total_reviews==d.review_window_total_positive+d.review_window_total_negative
        d['negative_complete_or_not_applicable']=(d.review_window_total_negative==0)|(truthcol(d,'negative_retrieval_complete')&truthcol(d,'negative_summary_index_consistent'))
        d['pain_encoding_complete']=(d.pain_text_n.fillna(0)==d.eligible_nonempty_pain_texts)&(d.pain_stable_eligible_n.fillna(0)==d.trilingual_negative_reviews_not_modified_after_week1)
        if not d.loc[d.count_query_success,'pain_encoding_complete'].all():raise ValueError('Provider per-window corpus/summary mismatch')
        d['launch_date']=pd.to_datetime(d.scenario_anchor_date,utc=True);d['forecast_time']=pd.to_datetime(d.window_end+1,unit='s',utc=True)
        d['label_bracket_available_time']=pd.to_datetime(d.label_bracket_available_time,utc=True)
        d['provider_sensitivity_analysis_eligible']=truthcol(d,'provider_initial_sensitivity_candidate')&truthcol(d,'conditional_target_available')&d.windows_match&d.count_query_success&d.count_equation_valid&d.negative_complete_or_not_applicable&d.pain_encoding_complete&(d.launch_date>=pd.Timestamp('2013-11-25',tz='UTC'))
        d['log_reviews']=np.log1p(d.review_window_total_reviews);d['approval']=d.review_window_total_positive/d.review_window_total_reviews.replace(0,np.nan)
        d['zero_reviews']=(d.review_window_total_reviews==0).astype(float);d['zero_negative']=(d.review_window_total_negative==0).astype(float)
        d['log_median_minutes']=np.log1p(d.negative_playtime_at_review_median_minutes);d['short_share']=d.negative_under_2h_fraction
        d.loc[d.negative_complete_or_not_applicable & d.pain_text_n.isna(),'pain_text_n']=0
        d['main_analysis_eligible']=False;d['anchor_source_in_combined_sensitivity']='provider_printed_firstReleaseDate_'+date_case
        d.to_csv(output/f'provider_{date_case}_joined_status.csv',index=False)
        extra=d[d.provider_sensitivity_analysis_eligible].copy();b=base.copy();b['anchor_source_in_combined_sensitivity']='official_utc_main'
        combined=pd.concat([b,extra],ignore_index=True);assert not combined.app_id.duplicated().any()
        combined.to_csv(output/f'augmented_{date_case}_analysis_panel.csv',index=False)
        name='provider_added_'+date_case
        result=fit_experiment(combined,name,args.main_output/name,test_cut,val_cut)
        result.update({'official_main_games_unchanged':len(base),'provider_addition_requested_games':len(target),'provider_added_complete_games':len(extra),'provider_added_in_test':int((extra.launch_date>=test_cut).sum()),'one_row_per_game_in_this_scenario':True,'not_date_selection_by_performance':True})
        json_write(args.main_output/name/'experiment_summary.json',result);added_summaries.append(result)
        windows_audits.append({'scenario':name,'target_games':len(target),'observed_count_windows':int(d.count_query_success.sum()),'added':len(extra),'held_partial_or_unmatched':len(target)-len(extra)})
    old=json.loads((args.main_output/'all_experiment_summaries.json').read_text());old=[x for x in old if not x['scenario'].startswith('provider_added_')]
    json_write(args.main_output/'all_experiment_summaries.json',old+added_summaries)
    manifest_path=args.main_output/'run_manifest.json'
    manifest=json.loads(manifest_path.read_text());manifest['experiments']=old+added_summaries
    manifest['provider_augmentation_completed']=True
    manifest['provider_augmentation_collector_readiness']=readiness
    manifest['provider_augmentation_execution_environment']={k:os.environ.get(k)for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']}
    manifest['provider_augmentation_elapsed_seconds']=time.perf_counter()-run_started
    paths=[args.reviews/'firstweek_counts.csv',args.reviews/'negative_game_features.csv',args.reviews/'negative_reviews_all_languages.jsonl',Path(__file__),HERE/'pain_corpus.py',HERE/'input_checks.py']+[args.targets/f'provider_{x}_targets_analysis.csv'for x in ['center','earliest','latest']]
    manifest['provider_augmentation_input_hashes']={str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in paths}
    json_write(manifest_path,manifest)
    json_write(output/'provider_addition_summary.json',{'raw_review_records_across_windows':n_all,'different_game_windows_with_eligible_text':len(pain),'never_count_overlapping_windows_as_independent_games':True,'main_official_results_unchanged':True,'scenarios':windows_audits,'diagnostic_only_games_not_added':True})
    print(json.dumps(added_summaries,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
