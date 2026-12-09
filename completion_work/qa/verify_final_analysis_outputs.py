"""Independent numerical audit of completed outputs; run only after final ready.

This is deliberately not imported by training. It never fits/selects an interval
model and does not read the held-out pain-review adjudication labels.
"""
from __future__ import annotations
import argparse,datetime as dt,hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import log_ndtr

ROOT=Path(__file__).resolve().parents[2]
ERRORS=[];CHECKS=[]
def readjson(p):return json.loads(Path(p).read_text())
def truth(s):return s.astype(str).str.lower().isin(['true','1','1.0'])
def record(name,ok,detail=None):
 item={'check':name,'pass':bool(ok)}
 if detail is not None:item['detail']=detail
 CHECKS.append(item)
 if not ok:ERRORS.append(item)
def near(name,a,b,atol=2e-7,rtol=2e-7):
 aa=np.asarray(a,float);bb=np.asarray(b,float)
 ok=aa.shape==bb.shape and np.allclose(aa,bb,atol=atol,rtol=rtol,equal_nan=True)
 gap=float(np.nanmax(np.abs(aa-bb))) if aa.shape==bb.shape and aa.size else None
 record(name,ok,{'max_abs_difference':gap,'shape_a':list(aa.shape),'shape_b':list(bb.shape)})
def stamp_columns(d):
 for col in ['launch_date','forecast_time','label_bracket_available_time']:
  if col in d:d[col]=pd.to_datetime(d[col],utc=True)
 return d
def prep_values(d,p):
 x=d[p['columns']].to_numpy(float) if p['columns'] else np.empty((len(d),0))
 mask=np.isnan(x);x=np.where(mask,np.asarray(p['fill']),x)
 x=np.column_stack([x,mask[:,p['missing_cols']].astype(float)])
 return np.column_stack([np.ones(len(d)),(x-np.asarray(p['mean']))/np.asarray(p['scale'])])
def check_prep(train,p,label):
 x=train[p['columns']].to_numpy(float) if p['columns'] else np.empty((len(train),0))
 med=np.asarray([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0 for c in x.T])
 near(label+'/training_medians',p['fill'],med)
 missing=np.where(np.isnan(x).any(axis=0))[0].tolist()
 record(label+'/training_missing_columns',p['missing_cols']==missing)
 augmented=np.column_stack([np.where(np.isnan(x),med,x),np.isnan(x[:,missing]).astype(float)])
 means=augmented.mean(axis=0);scales=augmented.std(axis=0);scales[scales<1e-10]=1
 near(label+'/training_means',p['mean'],means);near(label+'/training_scales',p['scale'],scales)
def interval_nll(mu,sigma,l,u):
 low=np.full(len(l),-np.inf);positive=l>0;low[positive]=np.log(l[positive]+.5)
 high=np.log(u+1.5);a=(low-mu)/sigma;b=(high-mu)/sigma
 lp=np.empty(len(a));right=a>=0
 for sel,upper,lower in [(right,-a,-b),(~right,b,a)]:
  lh=log_ndtr(upper[sel]);ll=log_ndtr(lower[sel]);lp[sel]=lh+np.log(-np.expm1(ll-lh))
 return -lp
def error_bounds(p,l,u):
 p=np.log1p(p);l=np.log1p(l);u=np.log1p(u)
 return np.maximum.reduce([l-p,p-u,np.zeros_like(p)]),np.maximum(abs(p-l),abs(p-u))
def diff_bounds(p,b,l,u):
 p,b,l,u=map(np.log1p,[p,b,l,u])
 yy=np.array([l,u,np.maximum(l,np.minimum(p,u)),np.maximum(l,np.minimum(b,u))])
 dd=abs(p[None,:]-yy)-abs(b[None,:]-yy)
 return dd.min(axis=0),dd.max(axis=0)
def bootstrap(v,months=None):
 rng=np.random.default_rng(20261209);stats=[]
 if months is None:
  for j in range(0,2000,40):
   take=rng.integers(len(v),size=(min(40,2000-j),len(v)));stats.extend(np.mean(v[take],axis=1))
 else:
  groups=sorted(set(months));values=[v[months==g] for g in groups]
  if len(groups)<2:return [None,None]
  # Select actual blocks, sum block totals, and divide by all selected games.
  totals=np.array([a.sum() for a in values]);sizes=np.array([len(a) for a in values])
  for j in range(0,2000,40):
   take=rng.integers(len(groups),size=(min(40,2000-j),len(groups)))
   stats.extend(totals[take].sum(axis=1)/sizes[take].sum(axis=1))
 return np.quantile(stats,[.025,.975])

def audit_intervals(main):
 manifest=readjson(main/'run_manifest.json')
 record('main/final_manifest_ready',manifest.get('full_collection_finished') and not manifest.get('debug_partial'))
 cuts=readjson(main/'frozen_calendar_cuts.json');testcut=pd.Timestamp(cuts['test_cut']);valcut=pd.Timestamp(cuts['validation_cut'])
 core=stamp_columns(pd.read_csv(main/'interval_analysis_panel.csv'))
 full=stamp_columns(pd.read_csv(main/'all_history_joined_field_status.csv'))
 record('main/source_frame_15161_unique',len(full)==15161 and not full.app_id.duplicated().any())
 record('main/core_unique',not core.app_id.duplicated().any())
 eligible=(truth(full.auxiliary_interval_analysis_candidate)&truth(full.review_window_query_success)
  &full.window_protocol_id.eq(full.review_window_protocol_id)&full.window_start.eq(full.review_window_start)
  &full.window_end.eq(full.review_window_end)&(full.review_window_total_positive+full.review_window_total_negative).eq(full.review_window_total_reviews)
  &(full.launch_date>=pd.Timestamp('2013-11-25',tz='UTC'))
  &((full.review_window_total_negative==0)|(truth(full.negative_retrieval_complete)&truth(full.negative_summary_index_consistent)))
  &(full.pain_text_n.fillna(0)==full.eligible_nonempty_pain_texts.fillna(-1))
  &(full.pain_stable_eligible_n.fillna(0)==full.trilingual_negative_reviews_not_modified_after_week1.fillna(-1)))
 record('main/complete_cohort_rule_independently_recomputed',set(core.app_id)==set(full.loc[eligible,'app_id']))
 expected_right=pd.concat([pd.to_datetime(core.d7_right_timestamp,utc=True),pd.to_datetime(core.d60_right_timestamp,utc=True)],axis=1).max(axis=1)
 record('main/label_timestamp_is_exact_later_right_point',core.label_bracket_available_time.eq(expected_right).all())
 record('main/forecast_exactly_window_end_plus1',core.forecast_time.eq(pd.to_datetime(core.window_end+1,unit='s',utc=True)).all())
 sorted_core=core.sort_values(['launch_date','app_id']);pre=sorted_core[sorted_core.launch_date<testcut]
 record('main/test_cut_is_frozen80percent_date',testcut==sorted_core.launch_date.iloc[int(len(sorted_core)*.8)])
 record('main/validation_cut_is_frozen75percent_pretest_date',valcut==pre.launch_date.iloc[int(len(pre)*.75)])
 summaries=readjson(main/'all_experiment_summaries.json');checked=[]
 for s in summaries:
  scenario=s['scenario'];out=main/scenario
  if s.get('status')!='completed':
   record(scenario+'/incomplete_explicit',False,s);continue
  if scenario.startswith('provider_added_'):
   suffix=scenario.removeprefix('provider_added_');data=stamp_columns(pd.read_csv(main/'provider_added_inputs'/f'augmented_{suffix}_analysis_panel.csv'))
  elif scenario=='verified_early_paid_anchor_replacement':data=stamp_columns(pd.read_csv(main/'early_paid_replacement_inputs/replacement_analysis_panel.csv'))
  elif scenario=='include_partial_negative_fetch':data=full.copy()
  else:data=core.copy()
  if scenario=='dictionary_v2_1_sensitivity':
   old=pd.read_csv(main/'pain_v2_sensitivity/pain_game_features.csv')
   data=data.drop(columns=['pain_tech_share','pain_content_share']).merge(old[['app_id','pain_tech_share','pain_content_share']],on='app_id',how='left',validate='one_to_one')
  if scenario=='timezone_offset_envelope':
   data['target_lower']=data.tz_envelope_lower;data['target_upper']=data.tz_envelope_upper
   data['label_bracket_available_time']=pd.concat([pd.to_datetime(data.tz_envelope_d7_right_timestamp,utc=True),pd.to_datetime(data.tz_envelope_d60_right_timestamp,utc=True)],axis=1).max(axis=1)+pd.Timedelta(hours=12)
  split=stamp_columns(pd.read_csv(out/'split_manifest.csv'));pred=stamp_columns(pd.read_csv(out/'test_game_predictions.csv'))
  if scenario=='verified_early_paid_anchor_replacement':
   dispositions=pd.read_csv(main/'early_paid_replacement_inputs/all_bounded_audit_replacement_dispositions.csv')
   earlier=pd.read_csv(main/'early_paid_replacement_inputs/earlier_paid_window_joined_status.csv')
   removed=set(dispositions.loc[truth(dispositions.verified_reanchor_required),'app_id'])
   added=set(earlier.loc[truth(earlier.early_paid_replacement_eligible),'app_id'])
   record(scenario+'/independent_remove_then_add_set',set(data.app_id)==((set(core.app_id)-removed)|added))
   record(scenario+'/no_old_and_new_app_duplicates',not data.app_id.duplicated().any())
   record(scenario+'/source_qualified_continuous_additions',truth(earlier.loc[truth(earlier.early_paid_replacement_eligible),'continuous_public_paid_access']).all())
  record(scenario+'/split_unique',not split.app_id.duplicated().any())
  record(scenario+'/all_split_rows_from_panel',set(split.app_id)<=set(data.app_id))
  data=data.set_index('app_id').loc[split.app_id].reset_index()
  record(scenario+'/n_games_matches',len(data)==s['n_games'])
  record(scenario+'/fixed_test_cut',pd.Timestamp(s['test_cut'])==testcut)
  record(scenario+'/fixed_validation_cut',pd.Timestamp(s['validation_cut'])==valcut)
  test=data[data.launch_date>=testcut];first_test=test.forecast_time.min()
  validation=data[(data.launch_date>=valcut)&(data.launch_date<testcut)&(data.label_bracket_available_time<first_test)]
  first_val=validation.forecast_time.min();inner=data[(data.launch_date<valcut)&(data.label_bracket_available_time<first_val)]
  train=data[(data.launch_date<testcut)&(data.label_bracket_available_time<first_test)]
  record(scenario+'/test_ids_exact',set(pred.app_id)==set(test.app_id) and len(pred)==len(test))
  record(scenario+'/final_training_ids_exact',set(split.loc[truth(split.used_in_final_training),'app_id'])==set(train.app_id))
  record(scenario+'/validation_ids_exact',set(split.loc[split.split.eq('validation'),'app_id'])==set(validation.app_id))
  record(scenario+'/inner_training_ids_exact',set(split.loc[split.split.eq('inner_training'),'app_id'])==set(inner.app_id))
  record(scenario+'/all_counts_match',all(s[k]==v for k,v in [('test_n',len(test)),('train_n',len(train)),('validation_n',len(validation)),('inner_train_n',len(inner))]))
  record(scenario+'/right_bracket_purge',train.label_bracket_available_time.max()<first_test and validation.label_bracket_available_time.max()<first_test and inner.label_bracket_available_time.max()<first_val)
  ordered=data.set_index('app_id').loc[pred.app_id]
  lo=pred.target_lower.to_numpy(float);hi=pred.target_upper.to_numpy(float)
  near(scenario+'/targets_lower',lo,ordered.target_lower.to_numpy(float));near(scenario+'/targets_upper',hi,ordered.target_upper.to_numpy(float))
  metrics=pd.read_csv(out/'model_metrics.csv').set_index('model');models=readjson(out/'fitted_models.json')
  tune=pd.read_csv(out/'validation_tuning.csv');pair_mask=hi[:,None]<lo[None,:];comparable=int(pair_mask.sum())
  for name,obj in models.items():
   prefix=scenario+'/'+name;p=obj['preprocessor'];model=obj['model'];check_prep(train,p,prefix)
   record(prefix+'/fit_success',model['optimization']['success'])
   choice=tune[tune.model.eq(name)].sort_values('validation_nll',kind='stable').iloc[0]
   near(prefix+'/alpha_chosen_only_by_validation',model['alpha'],choice.alpha)
   mu=prep_values(ordered,p)@np.asarray(model['coef']);point=np.maximum(0,np.expm1(np.clip(mu,-35,35)))
   record(prefix+'/finite_nonnegative_predictions',np.isfinite(point).all() and (point>=0).all())
   near(prefix+'/saved_prediction',pred[name+'_prediction'],point,atol=2e-6)
   nll=interval_nll(mu,model['sigma'],lo,hi);near(prefix+'/saved_interval_nll',pred[name+'_interval_nll'],nll)
   lower,upper=error_bounds(point,lo,hi)
   near(prefix+'/saved_log_MAE_lower',pred[name+'_log_mae_lower'],lower);near(prefix+'/saved_log_MAE_upper',pred[name+'_log_mae_upper'],upper)
   m=metrics.loc[name];near(prefix+'/mean_nll',m.test_interval_nll,nll.mean());near(prefix+'/mean_MAE_bounds',[m.test_log_mae_lower_bound,m.test_log_mae_upper_bound],[lower.mean(),upper.mean()])
   ties=int(((point[:,None]==point[None,:])&pair_mask).sum());correct=int(((point[:,None]<point[None,:])&pair_mask).sum())
   record(prefix+'/comparable_pair_count',int(m.comparable_pairs)==comparable)
   if comparable:near(prefix+'/pair_concordance',m.concordance,(correct+.5*ties)/comparable)
  for pair in readjson(out/'paired_comparisons.json'):
   name=pair['model'];prefix=scenario+'/'+name+'/paired';diff=pred[name+'_interval_nll'].to_numpy()-pred.baseline_interval_nll.to_numpy()
   dl,du=diff_bounds(pred[name+'_prediction'].to_numpy(),pred.baseline_prediction.to_numpy(),lo,hi)
   near(prefix+'/mean_nll_difference',pair['interval_nll_difference'],diff.mean())
   near(prefix+'/shared_target_tight_error_difference_bounds',[pair['true_log_mae_difference_identified_lower'],pair['true_log_mae_difference_identified_upper']],[dl.mean(),du.mean()])
   # Recompute both sampling schemes for the primary experiment; supplementary
   # metrics already use the same statically-reviewed bootstrap implementation.
   if scenario=='main_all_widths_complete':
    months=pred.launch_date.dt.strftime('%Y-%m').to_numpy()
    near(prefix+'/independent_game_bootstrap',pair['interval_nll_difference_bootstrap95'],bootstrap(diff))
    near(prefix+'/independent_month_block_bootstrap',pair['month_cluster_bootstrap95'],bootstrap(diff,months))
  checked.append({'scenario':scenario,'games':len(data),'train':len(train),'test':len(test),'models':len(models)})
 return core,checked

def audit_current_income(folder):
 status=stamp_columns(pd.read_csv(folder/'current_snapshot_joined_field_status.csv'))
 record('income/16_source_rows',len(status)==16 and not status.app_id.duplicated().any())
 record('income/911_and_thief_conflicts_preserved',{503560,704850}<=set(status.loc[truth(status.target_source_version_conflict),'app_id']))
 summary=readjson(folder/'summary.json');records=[]
 for scenario in sorted({x['scenario'] for x in summary['models']}):
  cohort=stamp_columns(pd.read_csv(folder/f'{scenario}_cohort.csv'));cohort['notional_target_end']=pd.to_datetime(cohort.notional_target_end,utc=True)
  pp=stamp_columns(pd.read_csv(folder/f'{scenario}_predictions.csv'));fitted=readjson(folder/f'{scenario}_fitted_models.json')
  if scenario=='current_verified_basegame_complete':
   record('income/core_no_source_conflict',not truth(cohort.target_source_version_conflict).any())
   record('income/core_old11_only',truth(cohort.old_fixed11).all())
   record('income/core_all_features_complete',truth(cohort.current_features_complete).all())
  for _,r in pp.iterrows():
   train=cohort[cohort.notional_target_end<r.forecast_time]
   ids={int(x) for x in str(r.train_app_ids).split('|')}
   record(scenario+f'/{r.app_id}/past_training_exact',ids==set(train.app_id) and len(train)>=4 and int(r.train_n)==len(train) and r.app_id not in ids)
   test=cohort[cohort.app_id.eq(r.app_id)]
   for model in [m for m in fitted if m['test_app_id']==r.app_id]:
    name=model['model'];prefix=scenario+f'/{r.app_id}/'+name;p=model['preprocessing'];check_prep(train,p,prefix)
    record(prefix+'/alpha1',model['alpha']==1)
    xx=prep_values(test,p)[:,1:];prediction=max(0,float(np.expm1(xx@np.asarray(model['coef'])+model['intercept'])[0]))
    record(prefix+'/finite_prediction',np.isfinite(prediction) and prediction>=0)
    near(prefix+'/saved_prediction',r[name+'_prediction_usd'],prediction,atol=2e-6)
    near(prefix+'/log_error',r[name+'_log_abs_error'],abs(np.log1p(prediction)-np.log1p(r.reported_R31_60_usd)))
    # Independently solve the fixed Ridge normal equations on the declared
    # training subset, rather than invoke the estimator used by the analysis.
    x=prep_values(train,p)[:,1:];y=np.log1p(train.R31_60_usd.to_numpy(float));xm=x.mean(0);ym=y.mean()
    xx=x-xm;coef=np.linalg.solve(xx.T@xx+np.eye(xx.shape[1]),xx.T@(y-ym));intercept=ym-xm@coef
    near(prefix+'/independent_Ridge_coef',model['coef'],coef);near(prefix+'/independent_Ridge_intercept',model['intercept'],intercept)
  for s in [s for s in summary['models'] if s['scenario']==scenario]:
   name=s['model'];err=pp[name+'_log_abs_error'].to_numpy();diff=err-pp.baseline_log_abs_error.to_numpy()
   near(scenario+'/'+name+'/mean_log_error',s['log_mae'],err.mean());near(scenario+'/'+name+'/paired_mean',s['minus_baseline_log_mae'],diff.mean())
   near(scenario+'/'+name+'/bootstrap',s['paired_bootstrap95'],bootstrap(diff))
  records.append({'scenario':scenario,'cohort_games':len(cohort),'test_games':len(pp),'saved_models':len(fitted)})
 return records

def audit_legacy_income(folder):
 source=ROOT/'completion_work/legacy_recovered/income15.csv'
 raw=pd.read_csv(source);raw['launch_date']=pd.to_datetime(raw.first_paid_release_date,utc=True)
 raw['forecast_time']=raw.launch_date+pd.Timedelta(days=7)
 raw['notional_target_end']=raw.launch_date+pd.Timedelta(days=60)
 raw['publication_date']=pd.to_datetime(raw.source_date,utc=True)
 raw['log_reviews']=np.log1p(raw.review_unchanged_as_of_cutoff)
 raw['approval']=raw.review_approval_unchanged
 raw['log_median_minutes']=np.log1p(raw.review_median_minutes_at_review)
 raw['short_share']=raw.review_short_share_under120
 broad=truth(raw.analysis_use_recommended)&truth(raw.base_game_only)&truth(raw.date_matches_review_window)
 definitions={'complete9':truth(raw.ready_for_retrospective_auxiliary_timing_analysis),
              'near_complete_verified11':broad&truth(raw.official_launch_evidence_verified),
              'broader12_earlier_alpha_conflict':broad}
 fixed_sizes={'complete9':9,'near_complete_verified11':11,'broader12_earlier_alpha_conflict':12}
 columns={'baseline':['log_reviews','approval'],
          'plus_playtime':['log_reviews','approval','log_median_minutes','short_share']}
 summary=readjson(folder/'summary.json');reported={r['cohort']:r for r in summary['models']};results=[]
 record('legacy_income/source_hash',summary['source_sha256']==hashlib.sha256(source.read_bytes()).hexdigest())
 record('legacy_income/exactly_three_fixed_cohorts',set(reported)==set(definitions))
 for name,mask in definitions.items():
  df=raw[mask].sort_values(['launch_date','app_id']).copy()
  saved=pd.read_csv(folder/f'{name}_cohort.csv')
  pp=stamp_columns(pd.read_csv(folder/f'{name}_predictions.csv'))
  models=readjson(folder/f'{name}_fitted_folds.json');s=reported[name]
  record(name+'/fixed_scope_from_original_source',len(df)==fixed_sizes[name] and set(saved.app_id)==set(df.app_id) and not saved.app_id.duplicated().any())
  expected_test=[int(row.app_id) for _,row in df.iterrows() if (df.notional_target_end<row.forecast_time).sum()>=4]
  record(name+'/test_ids_after_minimum_four_past_games',pp.app_id.tolist()==expected_test and len(pp)==s['test_n'])
  record(name+'/two_fits_per_forecast',len(models)==2*len(pp))
  for _,r in pp.iterrows():
   case=df[df.app_id.eq(r.app_id)].iloc[0]
   train=df[df.notional_target_end<case.forecast_time]
   prefix=f'legacy_income/{name}/{int(r.app_id)}'
   ids=[int(v) for v in str(r.train_app_ids).split('|')]
   record(prefix+'/training_ids_and_time_purge',ids==train.app_id.tolist() and int(r.train_n)==len(train) and len(train)>=4 and r.app_id not in ids and train.notional_target_end.max()<case.forecast_time)
   record(prefix+'/forecast_date',r.forecast_time==case.forecast_time and r.launch_date==case.launch_date)
   near(prefix+'/source_revenue_target',r.reported_R31_60_usd,case.R31_60_usd)
   record(prefix+'/reported_precision',r.reported_precision_each_cumulative_usd==1000)
   published=case.publication_date<=case.forecast_time
   record(prefix+'/publication_limit_preserved',bool(r.source_was_published_by_forecast)==bool(published) and pd.Timestamp(r.source_publication_date)==case.publication_date and bool(r.not_original_day8_60_net_units))
   matched=[m for m in models if m['game']==r.app_id]
   record(prefix+'/exact_model_names',{m['model'] for m in matched}==set(columns) and len(matched)==2)
   for model in matched:
    key=model['model'];cols=columns[key];label=prefix+'/'+key
    record(label+'/predeclared_features_and_alpha',model['features']==cols and model['ridge_alpha']==1)
    x=train[cols].to_numpy(float);t=case[cols].to_numpy(float);y=np.log1p(train.R31_60_usd.to_numpy(float))
    record(label+'/source_features_finite',np.isfinite(x).all() and np.isfinite(t).all())
    mean=x.mean(axis=0);scale=x.std(axis=0);scale[scale<1e-10]=1
    near(label+'/training_only_scale_mean',model['scale_mean'],mean)
    near(label+'/training_only_scale_std',model['scale_std'],scale)
    x=(x-mean)/scale;t=(t-mean)/scale;xm=x.mean(axis=0);ym=y.mean();center=x-xm
    coef=np.linalg.solve(center.T@center+np.eye(len(cols)),center.T@(y-ym))
    intercept=ym-xm@coef
    near(label+'/independent_Ridge_coef',model['coef'],coef)
    near(label+'/independent_Ridge_intercept',model['intercept'],intercept)
    prediction=max(0,float(np.expm1(t@coef+intercept)))
    near(label+'/independent_prediction_usd',r[key+'_predicted_usd'],prediction,atol=2e-6)
    near(label+'/log_error',r[key+'_log_abs_error'],abs(np.log1p(prediction)-np.log1p(case.R31_60_usd)))
    near(label+'/usd_error',r[key+'_abs_error_usd'],abs(prediction-case.R31_60_usd),atol=2e-6)
  difference=pp.plus_playtime_log_abs_error.to_numpy()-pp.baseline_log_abs_error.to_numpy()
  record(name+'/cohort_size',s['eligible_n']==len(df))
  near(name+'/train_n_range',s['train_n_range'],[pp.train_n.min(),pp.train_n.max()])
  near(name+'/baseline_log_mae',s['baseline_log_mae'],pp.baseline_log_abs_error.mean())
  near(name+'/playtime_log_mae',s['plus_playtime_log_mae'],pp.plus_playtime_log_abs_error.mean())
  near(name+'/paired_log_error_difference',s['log_mae_difference'],difference.mean())
  near(name+'/paired_bootstrap',s['paired_game_bootstrap95'],bootstrap(difference))
  near(name+'/median_abs_error_usd_baseline',s['median_abs_error_usd_baseline'],pp.baseline_abs_error_usd.median())
  near(name+'/median_abs_error_usd_plus_playtime',s['median_abs_error_usd_plus_playtime'],pp.plus_playtime_abs_error_usd.median())
  record(name+'/improved_game_count',s['improved_games']==int((difference<0).sum()))
  record(name+'/historical_publication_flag',s['genuinely_source_available_in_historical_forecast']==int(truth(pp.source_was_published_by_forecast).sum()) and s['posthoc_source_timing_simulation'] is True and s['original_day8_60_net_units'] is False)
  results.append({'scenario':name,'cohort_games':len(df),'test_games':len(pp),'saved_models':len(models)})
 return results

def audit_external(folder,core):
 source=pd.read_csv(ROOT/'completion_work/qa/external_net_sales_cases.csv').set_index('app_id')
 state=pd.read_csv(folder/'external_feature_joined_status.csv').set_index('app_id');pp=pd.read_csv(folder/'case_predictions.csv');fit=readjson(folder/'fitted_models.json');summary=readjson(folder/'summary.json')
 ids=set(source.index);record('external/frozen_3_case_ids',ids=={3829280,3751730,1730540} and set(pp.app_id)==ids)
 record('external/all_3_held_out',not ids&set(core.app_id));record('external/exactly_12_fits',len(fit)==12 and len(pp)==12)
 record('external/no_pooled_gain',summary['aggregate_gain_or_p_value_computed'] is False)
 for aid in ids:
  row=state.loc[aid];forecast=pd.Timestamp(row.case_forecast_time)
  train=core[(core.label_bracket_available_time<forecast)&(core.launch_date<forecast)&~core.app_id.isin(ids)]
  manifest=pd.read_csv(folder/f'case_{aid}_training_manifest.csv')
  record(f'external/{aid}/training_ids_exact',set(manifest.app_id)==set(train.app_id) and len(manifest)==len(train))
  record(f'external/{aid}/label_purge',train.label_bracket_available_time.max()<forecast)
  record(f'external/{aid}/source_qualification_present',all(pd.notna(row[k]) for k in ['source_status','target_evidence_type','source_timezone_limit','day_anchor_uncertainty']))
  for model in [m for m in fit if m['app_id']==aid]:
   name=model['model_name'];prefix=f'external/{aid}/{name}';p=model['preprocessor'];m=model['model'];check_prep(train,p,prefix)
   record(prefix+'/fixed_alpha',m['alpha']==1);record(prefix+'/fit_success',m['optimization']['success'])
   mu=float(prep_values(pd.DataFrame([row]),p)@np.asarray(m['coef']));point=max(0,float(np.expm1(np.clip(mu,-35,35))))
   record(prefix+'/finite_prediction',np.isfinite(point) and point>=0)
   prediction=pp[pp.app_id.eq(aid)&pp.model.eq(name)].iloc[0]
   near(prefix+'/prediction',prediction.prediction_units,point,atol=2e-6)
   l,u=float(source.loc[aid,'target_lower']),float(source.loc[aid,'target_upper']);near(prefix+'/source_targets',[prediction.target_lower,prediction.target_upper],[l,u])
   el,eu=error_bounds(np.array([point]),np.array([l]),np.array([u]));near(prefix+'/error_bounds',[prediction.log_abs_error_lower,prediction.log_abs_error_upper],[el[0],eu[0]])
 comparisons=pd.read_csv(folder/'paired_case_error_bounds.csv')
 for _,r in comparisons.iterrows():
  pred=pp[pp.app_id.eq(r.app_id)].set_index('model');l=np.array([r.target_lower]);u=np.array([r.target_upper]);dl,du=diff_bounds(np.array([pred.loc[r.model,'prediction_units']]),np.array([pred.loc['baseline','prediction_units']]),l,u)
  near(f'external/{r.app_id}/{r.model}/paired_bounds',[r.log_abs_error_difference_lower,r.log_abs_error_difference_upper],[dl[0],du[0]])
 return {'cases':3,'fits':len(fit),'comparisons':len(comparisons)}

def main():
 p=argparse.ArgumentParser();p.add_argument('--main',type=Path,default=ROOT/'completion_work/analysis/outputs');p.add_argument('--income',type=Path,default=ROOT/'completion_work/analysis/actual_income_current_snapshot');p.add_argument('--legacy-income',type=Path,default=ROOT/'completion_work/analysis/actual_income');p.add_argument('--external',type=Path,default=ROOT/'completion_work/analysis/external_net_sales');p.add_argument('--report',type=Path,default=ROOT/'completion_work/qa/final_numerical_qa.json');a=p.parse_args()
 started=dt.datetime.now(dt.timezone.utc);core,scenarios=audit_intervals(a.main);income=audit_current_income(a.income);legacy=audit_legacy_income(a.legacy_income);external=audit_external(a.external,core)
 result={'status':'PASS' if not ERRORS else 'FAIL','pass':not ERRORS,'started_at_utc':started.isoformat(),'completed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'independent_verifier_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'interval_scenarios':scenarios,'legacy_income':legacy,'current_income':income,'external':external,'checks_count':len(CHECKS),'errors':ERRORS,'checks':CHECKS,'scope':'numerical reconstruction of all six declared analysis families, conditional models, splits, outputs and error bounds; not independent verification of actual sales or historical publication availability','read_final_third_batch_pain_labels':False}
 a.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k!='checks'},ensure_ascii=False,indent=2));assert not ERRORS

if __name__=='__main__':main()
