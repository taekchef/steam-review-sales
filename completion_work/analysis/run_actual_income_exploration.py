#!/usr/bin/env python3
"""Small independent reported-revenue retrospective experiment, separate target."""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from interval_model import bootstrap_mean

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT/'completion_work/legacy_recovered/income15.csv'
OUT=HERE/'actual_income'

def run():
    OUT.mkdir(parents=True,exist_ok=True)
    data=pd.read_csv(SOURCE)
    data['launch_date']=pd.to_datetime(data.first_paid_release_date,utc=True)
    data['forecast_time']=data.launch_date+pd.Timedelta(days=7)
    data['notional_target_end']=data.launch_date+pd.Timedelta(days=60)
    data['source_publication_date']=pd.to_datetime(data.source_date,utc=True)
    data['log_reviews']=np.log1p(data.review_unchanged_as_of_cutoff)
    data['approval']=data.review_approval_unchanged
    data['log_median_minutes']=np.log1p(data.review_median_minutes_at_review)
    data['short_share']=data.review_short_share_under120
    data['log_revenue']=np.log1p(data.R31_60_usd)
    baseline=['log_reviews','approval'];full=baseline+['log_median_minutes','short_share']
    data['source_was_published_by_forecast']=data.source_publication_date<=data.forecast_time
    main=data[data.ready_for_retrospective_auxiliary_timing_analysis==True].sort_values(['launch_date','app_id'])
    broad=data[(data.analysis_use_recommended==True)&(data.base_game_only==True)&(data.date_matches_review_window==True)].sort_values(['launch_date','app_id'])
    sensitivity=broad[broad.official_launch_evidence_verified==True]
    assert len(main)==9,(len(main),'changed legacy main scope')
    assert len(sensitivity)==11,(len(sensitivity),'changed verified near-complete scope')
    assert len(broad)==12,(len(broad),'changed legacy broad sensitivity scope')
    summary=[]
    for label,df in [('complete9',main),('near_complete_verified11',sensitivity),('broader12_earlier_alpha_conflict',broad)]:
        rows=[];folds=[]
        for _,r in df.iterrows():
            train=df[df.notional_target_end<r.forecast_time]
            if len(train)<4: continue
            assert r.app_id not in set(train.app_id)
            row={'app_id':int(r.app_id),'name':r['name'],'launch_date':r.launch_date.isoformat(),'forecast_time':r.forecast_time.isoformat(),'train_n':len(train),'train_app_ids':'|'.join(map(str,train.app_id)),'reported_R31_60_usd':float(r.R31_60_usd),'reported_precision_each_cumulative_usd':1000,'firstweek_stable_review_count':int(r.review_unchanged_as_of_cutoff),'review_retrieval_complete':bool(r.review_retrieval_complete),'source_publication_date':r.source_publication_date.isoformat(),'source_was_published_by_forecast':bool(r.source_was_published_by_forecast),'not_original_day8_60_net_units':True}
            for name,cols in [('baseline',baseline),('plus_playtime',full)]:
                scale=StandardScaler().fit(train[cols]);X=scale.transform(train[cols]);T=scale.transform(pd.DataFrame([r[cols].to_dict()]))
                model=Ridge(alpha=1.0).fit(X,train.log_revenue)
                log_pred=float(model.predict(T)[0]);pred=float(max(0,np.expm1(log_pred)))
                row[name+'_predicted_usd']=pred;row[name+'_log_abs_error']=float(abs(np.log1p(pred)-r.log_revenue));row[name+'_abs_error_usd']=float(abs(pred-r.R31_60_usd))
                folds.append({'game':int(r.app_id),'model':name,'features':cols,'ridge_alpha':1.0,'scale_mean':scale.mean_.tolist(),'scale_std':scale.scale_.tolist(),'coef':model.coef_.tolist(),'intercept':float(model.intercept_)})
            rows.append(row)
        results=pd.DataFrame(rows);results.to_csv(OUT/f'{label}_predictions.csv',index=False)
        (OUT/f'{label}_fitted_folds.json').write_text(json.dumps(folds,ensure_ascii=False,indent=2)+'\n')
        difference=results.plus_playtime_log_abs_error-results.baseline_log_abs_error
        s={'cohort':label,'eligible_n':len(df),'test_n':len(results),'train_n_range':[int(results.train_n.min()),int(results.train_n.max())],'baseline_log_mae':float(results.baseline_log_abs_error.mean()),'plus_playtime_log_mae':float(results.plus_playtime_log_abs_error.mean()),'log_mae_difference':float(difference.mean()),'paired_game_bootstrap95':bootstrap_mean(difference.to_numpy()),'improved_games':int((difference<0).sum()),'median_abs_error_usd_baseline':float(results.baseline_abs_error_usd.median()),'median_abs_error_usd_plus_playtime':float(results.plus_playtime_abs_error_usd.median()),'genuinely_source_available_in_historical_forecast':int(results.source_was_published_by_forecast.sum()),'actual_published_gross_revenue':True,'original_day8_60_net_units':False,'posthoc_source_timing_simulation':True}
        summary.append(s)
        df.to_csv(OUT/f'{label}_cohort.csv',index=False)
    (OUT/'summary.json').write_text(json.dumps({'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'models':summary,'caveats':['9 main games, 11 verified-launch near-complete games, 12 broad games selected from one publisher group','12th sensitivity game Infection Free Zone has an earlier paid-alpha conflict in addition to one missing review','target is reported day31–60 gross revenue, not day8–60 net unit sales','reports rounded to whole thousands of USD','rolling labels use notional day60 maturity, actual report publication is later; retrospective simulation only','very few forecast cases are insufficient for generalization or reliable significance','no point-in-time review snapshot; stable current survivor subset','pain text not recovered for these actual-income games, not fabricated']},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=SOURCE)
    parser.add_argument('--output',type=Path,default=OUT)
    arguments=parser.parse_args()
    SOURCE=arguments.source;OUT=arguments.output
    run()
