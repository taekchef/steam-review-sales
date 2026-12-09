#!/usr/bin/env python3
"""Assemble and analyze the complete collected historical cohort offline."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import os
import time
import platform
import warnings
import importlib.util
import numpy as np
import pandas as pd
from interval_model import (Preprocess,IntervalGaussian,absolute_error_bounds,
    paired_error_difference_bounds,bootstrap_mean,cluster_bootstrap_mean,disjoint_pair_concordance)
from pain_corpus import code_corpus,VERSION
from input_checks import make_window_lookup,verify_table_windows,require_export_ready

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
BASE=['log_reviews','approval','zero_reviews','zero_negative']
TIME=['log_median_minutes','short_share']
PAIN=['pain_tech_share','pain_content_share']
MODELS={'intercept':[], 'approval_only':['approval','zero_reviews','zero_negative'],
        'reviews_only':['log_reviews','zero_reviews','zero_negative'],
        'baseline':BASE,'plus_playtime':BASE+TIME,'plus_pain':BASE+PAIN,'full':BASE+TIME+PAIN}
ALPHAS=[.001,.01,.1,1.,10.]

def truthcol(df,name):
    return df[name].astype(str).str.lower().isin(['true','1','1.0'])

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def json_write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def build_panel(args):
    targets=pd.read_csv(args.targets)
    counts=pd.read_csv(args.reviews/'firstweek_counts.csv')
    negatives=pd.read_csv(args.reviews/'negative_game_features.csv')
    corpus=args.reviews/'negative_reviews_all_languages.jsonl'
    lookup=make_window_lookup(counts);verify_table_windows(negatives,lookup)
    code_corpus(corpus,args.output/'pain',window_lookup=lookup)
    pain=pd.read_csv(args.output/'pain/pain_game_features.csv')
    for d in (targets,counts,negatives,pain):
        if d.app_id.duplicated().any(): raise ValueError('Duplicate game ID in one-game table')
    count_cols=['app_id','window_protocol_id','window_start','window_end','window_query_success','window_total_reviews','window_total_positive','window_total_negative']
    c=counts[count_cols].rename(columns={x:'review_'+x for x in count_cols if x!='app_id'})
    panel=targets.merge(c,on='app_id',how='left',validate='one_to_one')
    ncols=['app_id','negative_retrieval_complete','eligible_negative_reviews_with_playtime','negative_playtime_at_review_median_minutes','negative_under_2h_fraction','trilingual_negative_reviews_not_modified_after_week1','eligible_playtime_records_above_7_calendar_days']
    for col in ['negative_summary_index_consistent','negative_index_count_from_summary','negative_index_count_during_fetch','negative_reviews_retrieved_unique','eligible_nonempty_pain_texts','eligible_pain_text_missing_or_blank']:
        if col in negatives: ncols.append(col)
    panel=panel.merge(negatives[ncols],on='app_id',how='left',validate='one_to_one').merge(pain,on='app_id',how='left',validate='one_to_one')
    panel['count_query_success']=truthcol(panel,'review_window_query_success')
    panel['windows_match']=(panel.window_protocol_id==panel.review_window_protocol_id)&(panel.window_start==panel.review_window_start)&(panel.window_end==panel.review_window_end)
    panel['count_equation_valid']=(panel.review_window_total_positive+panel.review_window_total_negative==panel.review_window_total_reviews)
    panel['launch_date']=pd.to_datetime(panel.launch_date_utc,utc=True)
    panel['reviews_era_comparable']=panel.launch_date>=pd.Timestamp('2013-11-25',tz='UTC')
    complete_negative=truthcol(panel,'negative_retrieval_complete')
    if 'negative_summary_index_consistent' in panel:
        complete_negative=complete_negative&truthcol(panel,'negative_summary_index_consistent')
    panel['negative_complete_or_not_applicable']=(panel.review_window_total_negative==0)|complete_negative
    panel['interval_base_eligible']=truthcol(panel,'auxiliary_interval_analysis_candidate')&panel.count_query_success&panel.windows_match&panel.count_equation_valid&panel.reviews_era_comparable
    panel['log_reviews']=np.log1p(panel.review_window_total_reviews)
    panel['approval']=panel.review_window_total_positive/panel.review_window_total_reviews.replace(0,np.nan)
    panel['zero_reviews']=(panel.review_window_total_reviews==0).astype(float)
    panel['zero_negative']=(panel.review_window_total_negative==0).astype(float)
    panel['log_median_minutes']=np.log1p(panel.negative_playtime_at_review_median_minutes)
    panel['short_share']=panel.negative_under_2h_fraction
    panel['has_review_playtime_exceeding_7d']=(panel.eligible_playtime_records_above_7_calendar_days>0).where(panel.eligible_playtime_records_above_7_calendar_days.notna(),pd.NA)
    # Counts of observed eligible text may be zero after a completed query. Ratios remain NA.
    panel.loc[panel.negative_complete_or_not_applicable & panel.pain_text_n.isna(),'pain_text_n']=0
    for col in ['pain_tech_n','pain_content_n']:
        panel.loc[panel.negative_complete_or_not_applicable & panel[col].isna(),col]=0
    if 'eligible_nonempty_pain_texts' not in panel:
        raise ValueError('Collector must export nonempty pain text eligibility separately from temporal eligibility')
    panel['pain_encoding_complete']=(panel.pain_text_n.fillna(0)==panel.eligible_nonempty_pain_texts.fillna(-1))&(panel.pain_stable_eligible_n.fillna(0)==panel.trilingual_negative_reviews_not_modified_after_week1.fillna(-1))
    if not args.debug_partial and not panel.loc[panel.count_query_success,'pain_encoding_complete'].all():
        bad=panel.loc[panel.count_query_success&~panel.pain_encoding_complete,['app_id','pain_text_n','eligible_nonempty_pain_texts','pain_stable_eligible_n','trilingual_negative_reviews_not_modified_after_week1']]
        bad.to_csv(args.output/'pain_corpus_export_mismatch.csv',index=False)
        raise ValueError('Frozen full corpus does not reproduce game-level eligible text counts')
    panel['main_analysis_eligible']=panel.interval_base_eligible&panel.negative_complete_or_not_applicable&panel.pain_encoding_complete
    panel['forecast_time']=pd.to_datetime(panel.window_end+1,unit='s',utc=True,errors='coerce')
    panel['label_bracket_available_time']=pd.concat([pd.to_datetime(panel.d7_right_timestamp,utc=True,errors='coerce'),pd.to_datetime(panel.d60_right_timestamp,utc=True,errors='coerce')],axis=1).max(axis=1)
    panel['source_actually_available_then']=False
    panel['source_availability_note']='retrospective source archive; right-bracket time only prevents mechanical future-point leakage, not revision/publication leakage'
    panel['original_exact_sales_experiment_ready']=False
    panel.to_csv(args.output/'all_history_joined_field_status.csv',index=False)
    main=panel[panel.main_analysis_eligible].copy().sort_values(['launch_date','app_id'])
    main.to_csv(args.output/'interval_analysis_panel.csv',index=False)
    sources={str(p):sha(p) for p in [args.targets,args.reviews/'firstweek_counts.csv',args.reviews/'negative_game_features.csv',corpus,HERE/'pain_features.py',HERE/'pain_corpus.py',HERE/'input_checks.py',HERE/'interval_model.py',Path(__file__)]}
    counts_out={'all_history_games':len(panel),'queried_games_in_history':int(panel.count_query_success.sum()),'aligned_successful_count_games':int((panel.count_query_success&panel.windows_match).sum()),'base_interval_paired_games':int(panel.interval_base_eligible.sum()),'main_complete_or_no_negative_games':len(main),'negative_partial_excluded_from_main':int((panel.interval_base_eligible&~panel.negative_complete_or_not_applicable).sum()),'main_zero_reviews':int((main.review_window_total_reviews==0).sum()),'main_zero_negative':int((main.review_window_total_negative==0).sum()),'main_playtime_defined':int(main.log_median_minutes.notna().sum()),'main_pain_defined':int(main.pain_tech_share.notna().sum()),'main_pain_text_at_least3':int((main.pain_text_n>=3).sum()),'main_pain_missing_blank_records':int(main.pain_missing_blank_n.sum()),'all_queried_stable_missing_blank_records':int(panel.pain_missing_blank_n.sum()),'main_games_with_playtime_above7d':int((main.eligible_playtime_records_above_7_calendar_days>0).sum()),'main_playtime_records_above7d':int(main.eligible_playtime_records_above_7_calendar_days.sum()),'all_queried_games_with_playtime_above7d':int((panel.eligible_playtime_records_above_7_calendar_days>0).sum()),'all_queried_playtime_records_above7d':int(panel.eligible_playtime_records_above_7_calendar_days.sum()),'source_hashes':sources,'pain_dictionary_version':VERSION}
    json_write(args.output/'cohort_summary.json',counts_out)
    return panel,main,counts_out

def cut_date(df,fraction):
    dates=df.sort_values(['launch_date','app_id']).launch_date
    return dates.iloc[min(len(dates)-1,int(len(dates)*fraction))]

def annotation_split_audit(main_df,test_cut,val_cut,out):
    """Disclose observed dictionary-development texts separately from target fit."""
    parts=[];inputs={}
    for filename,stage,development in [
        ('pain_blind_sample.csv','development_round1',True),
        ('pain_validation_blind_sample.csv','development_round2',True),
        ('pain_final_blind_sample.csv','frozen_dictionary_final_validation',False)]:
        path=HERE/filename;sample=pd.read_csv(path)
        game=sample[['app_id']].drop_duplicates().copy()
        game['annotation_stage']=stage;game['dictionary_development']=development
        parts.append(game);inputs[str(path)]=sha(path)
    audit=pd.concat(parts,ignore_index=True)
    development_ids=set(audit.loc[audit.dictionary_development,'app_id'])
    assert len(development_ids)==68
    assert not development_ids.intersection(audit.loc[~audit.dictionary_development,'app_id'])
    d=main_df.copy();test=d[d.launch_date>=test_cut];first_test=test.forecast_time.min()
    val=d[(d.launch_date>=val_cut)&(d.launch_date<test_cut)&(d.label_bracket_available_time<first_test)]
    first_val=val.forecast_time.min()
    inner=d[(d.launch_date<val_cut)&(d.label_bracket_available_time<first_val)]
    final=d[(d.launch_date<test_cut)&(d.label_bracket_available_time<first_test)]
    audit['in_main_analysis_cohort']=audit.app_id.isin(d.app_id)
    audit['ml_split']='outside_main_analysis_cohort'
    audit.loc[audit.in_main_analysis_cohort,'ml_split']='purged_unavailable_at_cut'
    for label,group in [('inner_training',inner),('validation',val),('test',test)]:
        audit.loc[audit.app_id.isin(group.app_id),'ml_split']=label
    audit['used_in_final_training']=audit.app_id.isin(final.app_id)
    audit['sales_target_used_to_develop_dictionary']=False
    audit.to_csv(out/'annotation_game_split_audit.csv',index=False)
    report={'dictionary_development_unique_games':len(development_ids),'final_dictionary_validation_unique_games':int(audit.loc[~audit.dictionary_development,'app_id'].nunique()),'development_games_in_main_test':int(audit.loc[audit.dictionary_development&audit.ml_split.eq('test'),'app_id'].nunique()),'final_validation_games_in_main_test':int(audit.loc[~audit.dictionary_development&audit.ml_split.eq('test'),'app_id'].nunique()),'sales_targets_used_for_dictionary_development':False,'final_validation_labels_used_to_revise_frozen_dictionary':False,'input_sha256':inputs,'counts_by_stage_and_split':audit.groupby(['annotation_stage','ml_split']).size().reset_index(name='games').to_dict('records'),'final_training_games_by_stage':audit[audit.used_in_final_training].groupby('annotation_stage').size().to_dict()}
    json_write(out/'annotation_game_split_summary.json',report)
    return development_ids,report

def fit_experiment(df,scenario,out,test_cut,val_cut):
    out.mkdir(parents=True,exist_ok=True)
    d=df.copy().sort_values(['launch_date','app_id']).reset_index(drop=True)
    test=d[d.launch_date>=test_cut].copy()
    first_test=test.forecast_time.min()
    # Hyperparameter selection must not use late validation outcomes that were
    # unavailable at the first test forecast, even if final fitting is purged.
    validation=d[(d.launch_date>=val_cut)&(d.launch_date<test_cut)&(d.label_bracket_available_time<first_test)].copy()
    if len(test)<10 or len(validation)<10: return {'scenario':scenario,'status':'insufficient_temporal_validation_or_test','n':len(d),'test_n':len(test),'validation_n':len(validation)}
    first_val=validation.forecast_time.min()
    training=d[(d.launch_date<val_cut)&(d.label_bracket_available_time<first_val)].copy()
    final_train=d[(d.launch_date<test_cut)&(d.label_bracket_available_time<first_test)].copy()
    if len(training)<30: return {'scenario':scenario,'status':'insufficient_training_after_purge','n':len(d),'train_n':len(training)}
    assert not (set(final_train.app_id)&set(test.app_id))
    assert final_train.label_bracket_available_time.max()<first_test
    assert validation.label_bracket_available_time.max()<first_test
    assert training.label_bracket_available_time.max()<first_val
    split=d[['app_id','name','launch_date','forecast_time','label_bracket_available_time']].copy()
    split['split']='purged_unavailable_at_cut'
    split.loc[split.app_id.isin(training.app_id),'split']='inner_training'
    split.loc[split.app_id.isin(validation.app_id),'split']='validation'
    split.loc[split.app_id.isin(test.app_id),'split']='test'
    split['used_in_final_training']=split.app_id.isin(final_train.app_id)
    split.to_csv(out/'split_manifest.csv',index=False)
    preds=test[['app_id','name','launch_date','forecast_time','target_lower','target_upper','target_width','review_window_total_reviews','review_window_total_negative','pain_text_n']].copy()
    rows=[]; fitted={};tuning=[]
    for name,cols in MODELS.items():
        prep=Preprocess(cols).fit(training);X=prep.transform(training);V=prep.transform(validation)
        best=None
        for alpha in (ALPHAS if cols else [0.]):
            model=IntervalGaussian(alpha).fit(X,training.target_lower,training.target_upper)
            loss=float(model.nll(V,validation.target_lower,validation.target_upper).mean())
            tuning.append({'model':name,'alpha':alpha,'validation_nll':loss,**model.optimization})
            if best is None or loss<best[0]: best=(loss,alpha)
        prep=Preprocess(cols).fit(final_train)
        model=IntervalGaussian(best[1]).fit(prep.transform(final_train),final_train.target_lower,final_train.target_upper)
        TX=prep.transform(test);point=model.predict(TX);nll=model.nll(TX,test.target_lower,test.target_upper)
        low,high=absolute_error_bounds(point,test.target_lower.to_numpy(),test.target_upper.to_numpy())
        pair=disjoint_pair_concordance(point,test.target_lower.to_numpy(),test.target_upper.to_numpy())
        preds[name+'_prediction']=point;preds[name+'_interval_nll']=nll;preds[name+'_log_mae_lower']=low;preds[name+'_log_mae_upper']=high
        rows.append({'scenario':scenario,'model':name,'n_games':len(d),'train_n':len(final_train),'inner_train_n':len(training),'validation_n':len(validation),'test_n':len(test),'alpha':best[1],'validation_nll':best[0],'test_interval_nll':float(nll.mean()),'test_log_mae_lower_bound':float(low.mean()),'test_log_mae_upper_bound':float(high.mean()),'point_inside_observed_interval_fraction':float((low==0).mean()),**pair,'fit_success':model.optimization['success']})
        fitted[name]={'preprocessor':prep.to_dict(),'model':model.to_dict()}
    comparisons=[]
    release_months=test.launch_date.dt.strftime('%Y-%m').to_numpy()
    release_month_blocks=int(len(np.unique(release_months)))
    monthly_rows=[]
    for name in ['reviews_only','plus_playtime','plus_pain','full']:
        nll=preds[name+'_interval_nll'].to_numpy()-preds.baseline_interval_nll.to_numpy()
        distance=preds[name+'_log_mae_lower'].to_numpy()-preds.baseline_log_mae_lower.to_numpy()
        dlo,dhi=paired_error_difference_bounds(preds[name+'_prediction'].to_numpy(),preds.baseline_prediction.to_numpy(),preds.target_lower.to_numpy(),preds.target_upper.to_numpy())
        preds[name+'_minus_baseline_true_mae_lower']=dlo;preds[name+'_minus_baseline_true_mae_upper']=dhi
        comparisons.append({'scenario':scenario,'model':name,'reference':'baseline','test_n':len(test),'interval_nll_difference':float(nll.mean()),'interval_nll_difference_bootstrap95':bootstrap_mean(nll),'month_cluster_bootstrap95':cluster_bootstrap_mean(nll,release_months),'test_release_month_blocks':release_month_blocks,'month_cluster_bootstrap_definition':'resample calendar release-month clusters with replacement; retain all games and game-weighted mean in each draw; fixed fitted models; 2000 draws seed20261209','minimum_log_distance_difference':float(distance.mean()),'minimum_log_distance_difference_bootstrap95':bootstrap_mean(distance),'true_log_mae_difference_identified_lower':float(dlo.mean()),'true_log_mae_difference_identified_upper':float(dhi.mean()),'true_log_mae_difference_bootstrap_outer95':[bootstrap_mean(dlo)[0],bootstrap_mean(dhi)[1]],'interval_nll_better_games':int((nll<0).sum()),'minimum_distance_better_games':int((distance<0).sum())})
        for month in np.unique(release_months):
            differences=nll[release_months==month]
            monthly_rows.append({'scenario':scenario,'model':name,'release_month':month,'games':len(differences),'sum_nll_difference':float(differences.sum()),'mean_nll_difference':float(differences.mean())})
    preds.to_csv(out/'test_game_predictions.csv',index=False)
    pd.DataFrame(rows).to_csv(out/'model_metrics.csv',index=False)
    pd.DataFrame(tuning).to_csv(out/'validation_tuning.csv',index=False)
    pd.DataFrame(monthly_rows).to_csv(out/'monthly_paired_differences.csv',index=False)
    json_write(out/'fitted_models.json',fitted)
    json_write(out/'paired_comparisons.json',comparisons)
    info={'scenario':scenario,'status':'completed','n_games':len(d),'test_n':len(test),'train_n':len(final_train),'validation_n':len(validation),'inner_train_n':len(training),'test_cut':test_cut.isoformat(),'validation_cut':val_cut.isoformat(),'first_test_forecast':first_test.isoformat(),'max_training_right_bracket':final_train.label_bracket_available_time.max().isoformat(),'zero_lower_fraction_test':float((test.target_lower==0).mean()),'zero_width_fraction_test':float((test.target_upper==test.target_lower).mean()),'median_interval_width_test':float(test.target_width.median()),'median_interval_log_width_test':float((np.log1p(test.target_upper)-np.log1p(test.target_lower)).median()),'test_launch_min':test.launch_date.min().isoformat(),'test_launch_max':test.launch_date.max().isoformat(),'test_release_month_blocks':release_month_blocks,'original_exact_experiment':False,'actual_sales_experiment':False}
    json_write(out/'experiment_summary.json',info)
    return info

def main():
    run_started=time.perf_counter()
    p=argparse.ArgumentParser();p.add_argument('--targets',type=Path,default=ROOT/'completion_work/targets/all_history_game_targets.csv');p.add_argument('--reviews',type=Path,default=ROOT/'completion_work/reviews');p.add_argument('--output',type=Path,default=HERE/'outputs');p.add_argument('--debug-partial',action='store_true');args=p.parse_args()
    progress=json.loads((args.reviews/'progress.json').read_text())
    if not args.debug_partial and not(progress.get('queue_finished') and progress.get('final_export')):
        raise SystemExit('Refusing final results: full collection/export is not complete. Use --debug-partial only for development.')
    readiness=None if args.debug_partial else require_export_ready(args.reviews,primary=True)
    args.output.mkdir(parents=True,exist_ok=True)
    panel,main_df,cohort=build_panel(args)
    if len(main_df)<70: raise SystemExit('Not enough completed rows for temporal pipeline development')
    test_cut=cut_date(main_df,.8);pre=main_df[main_df.launch_date<test_cut];val_cut=cut_date(pre,.75)
    json_write(args.output/'frozen_calendar_cuts.json',{'test_cut':test_cut.isoformat(),'validation_cut':val_cut.isoformat(),'debug_partial':args.debug_partial,'not_used_for_final_claims':args.debug_partial})
    development_ids,annotation_audit=annotation_split_audit(main_df,test_cut,val_cut,args.output)
    scenarios={'main_all_widths_complete':main_df,
        'brackets_each_le35d':main_df[truthcol(main_df,'brackets_each_at_most35_days')],
        'at_least3_stable_texts':main_df[main_df.pain_text_n>=3],
        'positive_lower_bound':main_df[main_df.target_lower>0],
        'same_provider_first_nonEA':main_df[truthcol(main_df,'official_date_equals_provider_first_date')&~truthcol(main_df,'source_early_access_flag')&~truthcol(main_df,'provider_first_vs_full_date_conflict')],
        'include_partial_negative_fetch':panel[panel.interval_base_eligible&panel.pain_encoding_complete].copy()}
    if annotation_audit['development_games_in_main_test']>0:
        scenarios['exclude_dictionary_development_games']=main_df[~main_df.app_id.isin(development_ids)].copy()
    if (main_df.eligible_playtime_records_above_7_calendar_days>0).any():
        scenarios['exclude_playtime_over7d_games']=main_df[main_df.eligible_playtime_records_above_7_calendar_days.eq(0)].copy()
    tz=main_df[truthcol(main_df,'tz_envelope_analysis_candidate')].copy()
    tz['target_lower']=tz.tz_envelope_lower;tz['target_upper']=tz.tz_envelope_upper;tz['target_width']=tz.target_upper-tz.target_lower
    tz['label_bracket_available_time']=pd.concat([pd.to_datetime(tz.tz_envelope_d7_right_timestamp,utc=True),pd.to_datetime(tz.tz_envelope_d60_right_timestamp,utc=True)],axis=1).max(axis=1)+pd.Timedelta(hours=12)
    scenarios['timezone_offset_envelope']=tz
    results=[]
    for name,data in scenarios.items():
        print('Running',name,len(data),flush=True)
        results.append(fit_experiment(data,name,args.output/name,test_cut,val_cut))
    # Measurement-version sensitivity: identical games, dates and outcomes;
    # only the previously frozen conservative pain dictionary changes.
    spec=importlib.util.spec_from_file_location('pain_v2_frozen',HERE/'pain_features_v2_1_frozen.py')
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    code_corpus(args.reviews/'negative_reviews_all_languages.jsonl',args.output/'pain_v2_sensitivity',dictionary=old,window_lookup=make_window_lookup(pd.read_csv(args.reviews/'firstweek_counts.csv')))
    old_pain=pd.read_csv(args.output/'pain_v2_sensitivity/pain_game_features.csv')
    v2=main_df.drop(columns=['pain_tech_share','pain_content_share']).merge(old_pain[['app_id','pain_tech_share','pain_content_share']],on='app_id',how='left',validate='one_to_one')
    results.append(fit_experiment(v2,'dictionary_v2_1_sensitivity',args.output/'dictionary_v2_1_sensitivity',test_cut,val_cut))
    json_write(args.output/'all_experiment_summaries.json',results)
    json_write(args.output/'run_manifest.json',{'full_collection_finished':progress.get('queue_finished',False),'debug_partial':args.debug_partial,'cohort':cohort,'experiments':results,'not_original_exact_target_experiment':True,'not_independent_actual_sales':True,'dictionary_annotation_split_audit':annotation_audit,'collector_final_readiness':readiness,'execution_environment':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'scipy':__import__('scipy').__version__,'OPENBLAS_NUM_THREADS':os.environ.get('OPENBLAS_NUM_THREADS'),'OMP_NUM_THREADS':os.environ.get('OMP_NUM_THREADS'),'MKL_NUM_THREADS':os.environ.get('MKL_NUM_THREADS')},'elapsed_seconds':time.perf_counter()-run_started})
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
