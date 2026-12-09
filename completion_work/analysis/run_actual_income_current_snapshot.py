#!/usr/bin/env python3
"""New common-snapshot revenue ablation; the prior 9/11/12 outputs stay intact."""
from __future__ import annotations
import argparse,json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from interval_model import Preprocess,bootstrap_mean
from pain_corpus import code_corpus,VERSION
from input_checks import make_window_lookup,verify_table_windows,require_export_ready

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
BASE=['log_reviews','approval'];TIME=['log_median_minutes','short_share'];PAIN=['pain_tech_share','pain_content_share']
MODELS={'baseline':BASE,'plus_playtime':BASE+TIME,'plus_pain':BASE+PAIN,'full':BASE+TIME+PAIN}

def truth(s):return s.astype(str).str.lower().isin(['true','1','1.0'])
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--reviews',type=Path,required=True);ap.add_argument('--targets',type=Path,default=ROOT/'completion_work/legacy_recovered/income15.csv');ap.add_argument('--extra-targets',type=Path);ap.add_argument('--output',type=Path,default=HERE/'actual_income_current_snapshot');a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    readiness=require_export_ready(a.reviews)
    (a.output/'collector_readiness.json').write_text(json.dumps(readiness,ensure_ascii=False,indent=2)+'\n')
    target=pd.read_csv(a.targets)
    fixed9=set(target.loc[truth(target.ready_for_retrospective_auxiliary_timing_analysis),'app_id'])
    fixed11=set(target.loc[truth(target.analysis_use_recommended)&truth(target.base_game_only)&truth(target.date_matches_review_window)&truth(target.official_launch_evidence_verified),'app_id'])
    fixed12=set(target.loc[truth(target.analysis_use_recommended)&truth(target.base_game_only)&truth(target.date_matches_review_window),'app_id'])
    assert (len(fixed9),len(fixed11),len(fixed12))==(9,11,12)
    extra_ids=set()
    if a.extra_targets:
        extra=pd.read_csv(a.extra_targets);extra_ids=set(extra.app_id)-set(target.app_id);target=pd.concat([target,extra[extra.app_id.isin(extra_ids)]],ignore_index=True)
    counts=pd.read_csv(a.reviews/'firstweek_counts.csv');ng=pd.read_csv(a.reviews/'negative_game_features.csv');corpus=a.reviews/'negative_reviews_all_languages.jsonl'
    lookup=make_window_lookup(counts);verify_table_windows(ng,lookup)
    code_corpus(corpus,a.output/'pain',window_lookup=lookup)
    pain=pd.read_csv(a.output/'pain/pain_game_features.csv')
    cc=['app_id','window_start','window_end','window_protocol_id','window_query_success','window_total_reviews','window_total_positive','window_total_negative']
    nc=['app_id','negative_retrieval_complete','trilingual_negative_reviews_not_modified_after_week1','eligible_nonempty_pain_texts','eligible_pain_text_missing_or_blank','eligible_negative_reviews_with_playtime','negative_playtime_at_review_median_minutes','negative_under_2h_fraction']
    if 'negative_summary_index_consistent'in ng:nc.append('negative_summary_index_consistent')
    data=target.merge(counts[cc],on='app_id',how='left',validate='one_to_one').merge(ng[nc],on='app_id',how='left',validate='one_to_one').merge(pain,on='app_id',how='left',validate='one_to_one')
    data['analysis_launch_anchor_date']=data.first_paid_release_date
    if 'model_launch_anchor_date' in data:
        use_extra=data.app_id.isin(extra_ids)&data.model_launch_anchor_date.notna()
        data.loc[use_extra,'analysis_launch_anchor_date']=data.loc[use_extra,'model_launch_anchor_date']
    data['launch_date']=pd.to_datetime(data.analysis_launch_anchor_date,utc=True)
    data['expected_window_start']=data.launch_date.astype('int64')//10**9
    data['same_calendar_window']=(data.window_start==data.expected_window_start)&(data.window_end==data.expected_window_start+604799)
    data['same_window_protocol']=data.window_protocol_id.eq('steam_utc_launch_date_calendar_day1_to_day7_v1')
    data['count_equation_valid']=data.window_total_reviews==data.window_total_positive+data.window_total_negative
    data['pain_encoding_complete']=(data.pain_text_n.fillna(0)==data.eligible_nonempty_pain_texts)&(data.pain_stable_eligible_n.fillna(0)==data.trilingual_negative_reviews_not_modified_after_week1)
    complete=truth(data.negative_retrieval_complete)|(data.window_total_negative==0)
    if 'negative_summary_index_consistent'in data:complete=complete&(truth(data.negative_summary_index_consistent)|(data.window_total_negative==0))
    data['current_features_complete']=truth(data.window_query_success)&data.count_equation_valid&data.same_calendar_window&data.same_window_protocol&data.pain_encoding_complete&complete
    data['log_reviews']=np.log1p(data.window_total_reviews);data['approval']=data.window_total_positive/data.window_total_reviews.replace(0,np.nan)
    data['log_median_minutes']=np.log1p(data.negative_playtime_at_review_median_minutes);data['short_share']=data.negative_under_2h_fraction
    data['forecast_time']=data.launch_date+pd.Timedelta(days=7);data['notional_target_end']=data.launch_date+pd.Timedelta(days=60);data['log_revenue']=np.log1p(data.R31_60_usd)
    data['source_publication_date']=pd.to_datetime(data.source_date,utc=True,errors='coerce')
    data['actual_source_published_by_forecast']=data.source_publication_date<=data.forecast_time
    data['old_fixed9']=data.app_id.isin(fixed9);data['old_fixed11']=data.app_id.isin(fixed11);data['old_fixed12']=data.app_id.isin(fixed12);data['added_scope_uncertain_game']=data.app_id.isin(extra_ids)
    data['target_source_version_conflict']=truth(data['source_version_conflict']) if 'source_version_conflict' in data else False
    # The frozen 15-row source already excludes Thief Simulator for its
    # 2,466k versus 2,457k R60 conflict; retain that known conflict as well.
    data.loc[data.app_id.eq(704850),'target_source_version_conflict']=True
    data['new_feature_protocol']='current_all_surviving_firstweek_purchase_count_and_approval_with_stable_trilingual_negative_v3_features'
    data['original_net_sales_experiment']=False
    data.to_csv(a.output/'current_snapshot_joined_field_status.csv',index=False)
    scopes={'current_verified_basegame_complete':fixed11,'fixed9_main':fixed9,'fixed11_near_complete':fixed11,'fixed12_earlier_alpha_sensitivity':fixed12}
    if extra_ids:scopes['fixed12_plus_911_scope_sensitivity']=fixed12|extra_ids
    summaries=[]
    for name,ids in scopes.items():
        eligibility=data.app_id.isin(ids)&data.current_features_complete
        if name=='current_verified_basegame_complete':
            eligibility=eligibility&(data.pain_text_n>0)&data.log_median_minutes.notna()&data.short_share.notna()&data.approval.notna()
        df=data[eligibility].copy().sort_values(['launch_date','app_id'])
        rows=[];models=[]
        for _,r in df.iterrows():
            train=df[df.notional_target_end<r.forecast_time]
            if len(train)<4:continue
            row={'app_id':int(r.app_id),'name':r['name'],'launch_date':r.launch_date.isoformat(),'forecast_time':r.forecast_time.isoformat(),'train_n':len(train),'train_app_ids':'|'.join(map(str,train.app_id)),'reported_R31_60_usd':float(r.R31_60_usd),'firstweek_total_current_surviving':int(r.window_total_reviews),'firstweek_stable_trilingual_negative_n':int(r.pain_text_n),'actual_source_published_by_forecast':bool(r.actual_source_published_by_forecast),'original_net_sales_target':False,'source_url':r.source_url,'source_publication_date':str(r.source_date),'target_source_version_conflict':bool(r.target_source_version_conflict),'scope_uncertain_added_game':bool(r.added_scope_uncertain_game),'training_includes_scope_uncertain_game':bool(train.added_scope_uncertain_game.any()),'training_includes_source_version_conflict':bool(train.target_source_version_conflict.any())}
            for model_name,columns in MODELS.items():
                prep=Preprocess(columns).fit(train);X=prep.transform(train)[:,1:];T=prep.transform(pd.DataFrame([r]))[:,1:]
                fitted=Ridge(alpha=1).fit(X,train.log_revenue);logpred=float(fitted.predict(T)[0]);pred=float(max(0,np.expm1(logpred)))
                row[model_name+'_prediction_usd']=pred;row[model_name+'_log_abs_error']=float(abs(np.log1p(pred)-r.log_revenue));row[model_name+'_abs_error_usd']=float(abs(pred-r.R31_60_usd))
                models.append({'test_app_id':int(r.app_id),'model':model_name,'alpha':1.,'preprocessing':prep.to_dict(),'coef':fitted.coef_.tolist(),'intercept':float(fitted.intercept_)})
            rows.append(row)
        pp=pd.DataFrame(rows);pp.to_csv(a.output/f'{name}_predictions.csv',index=False);df.to_csv(a.output/f'{name}_cohort.csv',index=False)
        (a.output/f'{name}_fitted_models.json').write_text(json.dumps(models,ensure_ascii=False,indent=2)+'\n')
        for model_name in MODELS:
            errors=pp[model_name+'_log_abs_error'];diff=errors-pp.baseline_log_abs_error
            summaries.append({'scenario':name,'model':model_name,'planned_games':len(ids),'matched_complete_games':len(df),'test_games':len(pp),'log_mae':float(errors.mean()),'median_absolute_error_usd':float(pp[model_name+'_abs_error_usd'].median()),'minus_baseline_log_mae':float(diff.mean()),'paired_bootstrap95':bootstrap_mean(diff.to_numpy()),'better_games_than_baseline':int((diff<0).sum())})
    (a.output/'summary.json').write_text(json.dumps({'models':summaries,'primary_current_scenario':'current_verified_basegame_complete','scope_frozen_before_new_snapshot_results':'all11 verified first-public-paid, basegame-only, no revenue conflict games, with current successful index and complete stable-negative features; not permanently capped at old9','source_target_sha256':sha(a.targets),'counts_sha256':sha(a.reviews/'firstweek_counts.csv'),'negative_features_sha256':sha(a.reviews/'negative_game_features.csv'),'corpus_sha256':sha(corpus),'pain_dictionary_version':VERSION,'pain_dictionary_sha256':sha(HERE/'pain_features.py'),'script_sha256':sha(Path(__file__)),'protocol_changed_from_legacy_stable_all_review_subset':True,'same_snapshot_internal_model_comparison':True,'source_publication_not_available_at_forecast':True,'not_actual_live_backtest':True,'never_merge_original_net_units_target':True,'extra_target_source':str(a.extra_targets)if a.extra_targets else None,'extra_target_source_sha256':sha(a.extra_targets)if a.extra_targets else None,'source_version_conflict_games':data.loc[data.target_source_version_conflict,'app_id'].astype(int).tolist(),'911_source_choice_note':'Use both 30d and 60d values from declared 2021H1 report only (817k,982k); earlier 60d value 779k differs; never splice or average reports. Disputed sensitivity only.'if extra_ids else None},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summaries,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
