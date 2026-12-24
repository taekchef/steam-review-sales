#!/usr/bin/env python3
"""Attach completed, explicitly scoped results to every original candidate."""
from pathlib import Path
import json,hashlib,sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
import pandas as pd

def yes(s):return s.astype(str).str.lower().isin(['true','1','1.0'])
def coverage_tables(out,dest):
    """Compare coverage using common observed registry fields, retaining unknowns."""
    year=pd.to_datetime(out.provisional_anchor_utc,utc=True,errors='coerce').dt.year
    year_band=year.apply(lambda x:'未知' if pd.isna(x) else '2013及以前' if x<=2013 else str(int(x)))
    price=pd.to_numeric(out.gamalytic_price_usd_at_snapshot,errors='coerce')
    price_band=pd.cut(price,bins=[-0.000001,0,5,10,20,40,float('inf')],labels=['0','(0,5]','(5,10]','(10,20]','(20,40]','40以上']).astype(object).fillna('未知')
    app_type=pd.to_numeric(out.official_app_type_code,errors='coerce').apply(lambda x:'未知或未查' if pd.isna(x) else '官方游戏类型0' if x==0 else '官方其他类型')
    week=pd.to_numeric(out.fullrun_review_window_total_reviews,errors='coerce')
    week_band=pd.cut(week,bins=[-0.000001,0,9,99,999,float('inf')],labels=['0','1—9','10—99','100—999','1000及以上']).astype(object).fillna('本轮未取得')
    dimensions={'暂定发售年份':year_band,'快照美元价格':price_band,'官方应用类型':app_type,'主历史队列首周购买评论数':week_band}
    cohorts={'全源目录':pd.Series(True,index=out.index),'暂定成熟正价队列':yes(out.mature_paid_acquisition_candidate),'历史档案帧':out.fullrun_in_historical_frame,'官方元数据日区间候选':yes(out.fullrun_auxiliary_interval_analysis_candidate),'完整主分析':yes(out.fullrun_main_analysis_eligible),'主最终训练':out.fullrun_used_in_final_training,'主测试':out.fullrun_main_split.eq('test')}
    spec=json.loads((ROOT/'completion_work/analysis/outputs/main_all_widths_complete/experiment_summary.json').read_text())
    if int(cohorts['主最终训练'].sum())!=int(spec['train_n']):raise ValueError('Coverage final-training membership differs from model')
    rows=[]
    for dimension,bands in dimensions.items():
        for name,mask in cohorts.items():
            counts=bands[mask].value_counts(dropna=False)
            for band,count in counts.items():rows.append({'dimension':dimension,'cohort':name,'category':str(band),'games':int(count),'cohort_games':int(mask.sum()),'within_cohort_fraction':float(count/mask.sum()) if mask.sum() else None})
    pd.DataFrame(rows).to_csv(dest/'coverage_by_year_price_type_reviews.csv',index=False)
    summaries=[]
    for name,mask in cohorts.items():
        d=out[mask];yr=year[mask];pr=price[mask];we=week[mask]
        summaries.append({'cohort':name,'games':len(d),'provisional_year_median':None if yr.dropna().empty else float(yr.median()),'snapshot_price_median_usd':None if pr.dropna().empty else float(pr.median()),'snapshot_price_observed_games':int(pr.notna().sum()),'week1_count_observed_games':int(we.notna().sum()),'week1_count_median_if_observed':None if we.dropna().empty else float(we.median()),'official_game_type0_games':int(app_type[mask].eq('官方游戏类型0').sum()),'official_type_unknown_games':int(app_type[mask].eq('未知或未查').sum())})
    pd.DataFrame(summaries).to_csv(dest/'coverage_summary.csv',index=False)
    (dest/'COVERAGE_NOTES_ZH.md').write_text('''# 覆盖差异比较\n\n比较使用同一个原注册表中的暂定发售年、Gamalytic当前快照美元价格及已核官方类型；它们不是全部已核首次付费年份、首周历史价格或游戏题材。评论数只统计本轮主历史队列实际取到的首周窗口，未采不填零；实际收入、独立净售、提供者日期等补充窗口另有各自的计数表，不叠加到本表主窗口字段。原目录不具有完整统一的类型/题材标签，因此不能声称完成全市场题材代表性校准。\n\n月度档案来自作者以Action条件组织的导出，不是Steam随机样本。表中占比是相应已知目录/框内描述，不用于总体加权、人口推断或声称外部代表性。\n''')
def main():
    source=ROOT/'fullscale_work/registry/all_source_appids.parquet'
    panel_path=ROOT/'completion_work/analysis/outputs/all_history_joined_field_status.csv'
    run=json.loads((panel_path.parent/'run_manifest.json').read_text())
    if run.get('debug_partial') or not run.get('full_collection_finished'):raise RuntimeError('Final model manifest required')
    registry=pd.read_parquet(source)
    panel=pd.read_csv(panel_path)
    if len(registry)!=142633 or registry.appid.duplicated().any():raise ValueError('Original full candidate registry changed')
    if len(panel)!=15161 or panel.app_id.duplicated().any():raise ValueError('Full historical frame must retain one row per original game')
    cols=['app_id','launch_date_utc','disposition_reason','disposition','count_query_success','windows_match','review_window_total_reviews','review_window_total_positive','review_window_total_negative','negative_complete_or_not_applicable','trilingual_negative_reviews_not_modified_after_week1','eligible_nonempty_pain_texts','eligible_pain_text_missing_or_blank','eligible_negative_reviews_with_playtime','pain_text_n','pain_tech_share','pain_content_share','eligible_playtime_records_above_7_calendar_days','target_lower','target_upper','auxiliary_interval_analysis_candidate','reviews_era_comparable','interval_base_eligible','main_analysis_eligible','source_actually_available_then','original_exact_sales_experiment_ready']
    cols=[c for c in cols if c in panel]
    p=panel[cols].rename(columns={c:'fullrun_'+c for c in cols if c!='app_id'})
    out=registry.merge(p,left_on='appid',right_on='app_id',how='left',validate='one_to_one').drop(columns='app_id')
    hist=out.appid.isin(panel.app_id)
    out['fullrun_in_historical_frame']=hist
    out['fullrun_research_disposition']='outside_examined_monthly_estimate_frame'
    out.loc[hist,'fullrun_research_disposition']='history_retained_with_explicit_target_or_feature_exclusion'
    eligible=yes(out.fullrun_main_analysis_eligible)
    out.loc[eligible,'fullrun_research_disposition']='included_in_completed_interval_auxiliary_research'
    split=pd.read_csv(panel_path.parent/'main_all_widths_complete/split_manifest.csv')
    smap=split.set_index('app_id')['split']
    out['fullrun_main_split']=out.appid.map(smap)
    out['fullrun_used_in_final_training']=out.appid.isin(split.loc[yes(split.used_in_final_training),'app_id'])
    out['fullrun_main_interval_target_is_independent_actual_units']=False
    ext=pd.read_csv(ROOT/'completion_work/qa/external_net_sales_cases.csv').set_index('app_id')
    ep=pd.read_csv(ROOT/'completion_work/analysis/external_net_sales/case_predictions.csv')
    out['fullrun_independent_net_case_target_available']=out.appid.isin(ext.index)
    out['fullrun_independent_net_case_evaluated']=out.appid.isin(ep.app_id)
    out['fullrun_independent_net_case_lower']=out.appid.map(ext.target_lower)
    out['fullrun_independent_net_case_upper']=out.appid.map(ext.target_upper)
    out['fullrun_independent_net_case_source_precision']=out.appid.map(ext.target_evidence_type)
    income=pd.read_csv(ROOT/'completion_work/analysis/actual_income_current_snapshot/current_snapshot_joined_field_status.csv')
    income_main=pd.read_csv(ROOT/'completion_work/analysis/actual_income_current_snapshot/current_verified_basegame_complete_cohort.csv')
    out['fullrun_actual_income_source_present']=out.appid.isin(income.app_id)
    out['fullrun_actual_income_primary_member']=out.appid.isin(income_main.app_id)
    out['fullrun_actual_income_source_version_conflict']=out.appid.isin(income.loc[yes(income.target_source_version_conflict),'app_id'])
    if out.fullrun_independent_net_case_evaluated.sum()!=3:raise ValueError('The three external cases must connect to the full registry')
    out['fullrun_more_than_5000_exact_sales_labels_achieved']=False
    out['fullrun_audit_date_China']='2026-12-09'
    dest=ROOT/'completion_work/registry';dest.mkdir(exist_ok=True)
    out.to_parquet(dest/'all_142633_candidates_with_final_status.parquet',index=False)
    out.to_csv(dest/'all_142633_candidates_with_final_status.csv',index=False)
    coverage_tables(out,dest)
    summary={'all_candidates_retained':len(out),'historical_frame_games':int(hist.sum()),'completed_main_interval_games':int(eligible.sum()),'independent_net_external_cases_evaluated':int(out.fullrun_independent_net_case_evaluated.sum()),'actual_income_sources':int(out.fullrun_actual_income_source_present.sum()),'actual_income_primary_games':int(out.fullrun_actual_income_primary_member.sum()),'strict_new_exact_sales_labels':0,'disposition_counts':out.fullrun_research_disposition.value_counts().to_dict(),'main_split_counts':out.fullrun_main_split.value_counts(dropna=False).rename(index={float('nan'):'not_main'}).to_dict(),'source_registry_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'source_final_panel_sha256':hashlib.sha256(panel_path.read_bytes()).hexdigest()}
    summary['main_split_counts']={str(k):int(v)for k,v in summary['main_split_counts'].items()}
    (dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False))
    (dest/'README.md').write_text('''# 全候选研究状态\n\n保留原始 142,633 行与原字段，在 `fullrun_` 前缀列追加本轮最终状态。原字段是先前快照，不回写成新事实。\n\n`included_in_completed_interval_auxiliary_research` 表示已在本轮区间辅助模型中处理；`fullrun_main_split` 区分训练、验证、测试或时间隔离。它不是独立实售样本资格。\n\n`outside_examined_monthly_estimate_frame` 仅表示没有进入本项目取得的月度估计档案帧，不表示该游戏没有实际销量，也不否认另有财报或净售案例目标。独立净售与实际收入是否已得、是否已检验，由相应的 `fullrun_independent_net_case_` 和 `fullrun_actual_income_` 字段单独表达。其他成熟候选继续保留完整取数队列，不以 5,000 截断。\n\n`fullrun_in_historical_frame` 对应 15,161 个历史档案编号。与官方日期不同的 provider 情景和实际财报收入补充单独存储，避免把同一游戏多窗口计为多款。\n''')

if __name__=='__main__':main()
