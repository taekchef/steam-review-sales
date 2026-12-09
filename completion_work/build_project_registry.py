#!/usr/bin/env python3
"""Attach completed, explicitly scoped results to every original candidate."""
from pathlib import Path
import json,hashlib,sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
import pandas as pd

def yes(s):return s.astype(str).str.lower().isin(['true','1','1.0'])
def main():
    source=ROOT/'fullscale_work/registry/all_source_appids.parquet'
    panel_path=ROOT/'completion_work/analysis/outputs/all_history_joined_field_status.csv'
    run=json.loads((panel_path.parent/'run_manifest.json').read_text())
    if run.get('debug_partial') or not run.get('full_collection_finished'):raise RuntimeError('Final model manifest required')
    registry=pd.read_parquet(source)
    panel=pd.read_csv(panel_path)
    cols=['app_id','launch_date_utc','disposition_reason','disposition','count_query_success','windows_match','review_window_total_reviews','review_window_total_positive','review_window_total_negative','negative_complete_or_not_applicable','trilingual_negative_reviews_not_modified_after_week1','eligible_negative_reviews_with_playtime','target_lower','target_upper','auxiliary_interval_analysis_candidate','reviews_era_comparable','interval_base_eligible','main_analysis_eligible','source_actually_available_then','original_exact_sales_experiment_ready']
    cols=[c for c in cols if c in panel]
    p=panel[cols].rename(columns={c:'fullrun_'+c for c in cols if c!='app_id'})
    out=registry.merge(p,left_on='appid',right_on='app_id',how='left',validate='one_to_one').drop(columns='app_id')
    hist=out.appid.isin(panel.app_id)
    out['fullrun_in_historical_frame']=hist
    out['fullrun_research_disposition']='no_usable_historical_target_in_the_examined_public_archives'
    out.loc[hist,'fullrun_research_disposition']='history_retained_with_explicit_target_or_feature_exclusion'
    eligible=yes(out.fullrun_main_analysis_eligible)
    out.loc[eligible,'fullrun_research_disposition']='included_in_completed_interval_auxiliary_research'
    split=pd.read_csv(panel_path.parent/'main_all_widths_complete/split_manifest.csv')
    smap=split.set_index('app_id')['split']
    out['fullrun_main_split']=out.appid.map(smap)
    out['fullrun_sales_are_independent_actual_units']=False
    out['fullrun_more_than_5000_exact_sales_labels_achieved']=False
    out['fullrun_audit_date_China']='2026-12-09'
    dest=ROOT/'completion_work/registry';dest.mkdir(exist_ok=True)
    out.to_parquet(dest/'all_142633_candidates_with_final_status.parquet',index=False)
    out.to_csv(dest/'all_142633_candidates_with_final_status.csv',index=False)
    summary={'all_candidates_retained':len(out),'historical_frame_games':int(hist.sum()),'completed_main_interval_games':int(eligible.sum()),'strict_new_exact_sales_labels':0,'disposition_counts':out.fullrun_research_disposition.value_counts().to_dict(),'main_split_counts':out.fullrun_main_split.value_counts(dropna=False).rename(index={float('nan'):'not_main'}).to_dict(),'source_registry_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'source_final_panel_sha256':hashlib.sha256(panel_path.read_bytes()).hexdigest()}
    summary['main_split_counts']={str(k):int(v)for k,v in summary['main_split_counts'].items()}
    (dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False))
    (dest/'README.md').write_text('''# 全候选研究状态\n\n保留原始 142,633 行与原字段，在 `fullrun_` 前缀列追加本轮最终状态。原字段是先前快照，不回写成新事实。\n\n`included_in_completed_interval_auxiliary_research` 表示已在本轮区间辅助模型中处理；`fullrun_main_split` 区分训练、验证、测试或时间隔离。它不是独立实售样本资格。\n\n`no_usable_historical_target_in_the_examined_public_archives` 只描述本项目已检查档案，不能解释为该游戏在所有可能来源都不存在销量。其他成熟候选继续留在授权历史全量接入队列，不以 5,000 截断。\n\n`fullrun_in_historical_frame` 对应 15,161 款历史档案帧。与官方日期不同的 provider 情景和实际财报收入补充单独存储，避免把同一游戏多窗口计为多款。\n''')

if __name__=='__main__':main()
