#!/usr/bin/env python3
"""Render research figures and a Chinese standalone result report offline."""
from pathlib import Path
import json
import argparse
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE=Path(__file__).resolve().parent;CODE_HERE=HERE;OUT=HERE/'outputs';FIG=HERE/'figures'
LABEL={'intercept':'仅截距','approval_only':'仅好评率','reviews_only':'仅评论数','baseline':'评论数＋好评率','plus_playtime':'基准＋发评时长','plus_pain':'基准＋痛点词典','full':'基准＋时长＋痛点'}
SCENARIO={'main_all_widths_complete':'主情景：全部区间宽度','brackets_each_le35d':'两端包围均 ≤35 天','at_least3_stable_texts':'至少 3 条稳定三语负评','positive_lower_bound':'销量区间下界 >0','same_provider_first_nonEA':'首日同日、无 EA 或首次/正式版冲突','include_partial_negative_fetch':'包含负评取回不完整记录','timezone_offset_envelope':'历史时钟 UTC−12 至 UTC＋14 包络','dictionary_v2_1_sensitivity':'保守 v2.1 痛点词典'}
SCENARIO.update({'provider_added_center':'加 provider 首发中心日候选','provider_added_earliest':'加 provider 首发最早日候选','provider_added_latest':'加 provider 首发最晚日候选'})
SCENARIO['exclude_dictionary_development_games']='排除词典开发的 68 个游戏'
SCENARIO['exclude_playtime_over7d_games']='排除出现发评时长 >7 天的游戏'
SCENARIO['verified_early_paid_anchor_replacement']='更早持续付费可玩日期情景'

def save(name):
    plt.gcf().tight_layout(rect=(0,.07,1,1))
    plt.savefig(FIG/(name+'.png'),dpi=200,bbox_inches='tight')
    plt.savefig(FIG/(name+'.svg'),bbox_inches='tight')
    plt.close()

def make_figures():
    FIG.mkdir(exist_ok=True)
    font_file=Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    if font_file.exists():
        font_manager.fontManager.addfont(str(font_file))
        family=font_manager.FontProperties(fname=str(font_file)).get_name()
    else:
        family='Noto Sans CJK SC'
        font_manager.findfont(family,fallback_to_default=False)
    plt.rcParams.update({'font.family':family,'axes.unicode_minus':False,'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold'})
    metrics=pd.read_csv(OUT/'main_all_widths_complete/model_metrics.csv')
    fig,ax=plt.subplots(figsize=(8.3,4.6));y=np.arange(len(metrics));colors=['#94a3b8']*len(y);colors[3]='#285d8f';colors[6]='#b66b32'
    ax.barh(y,metrics.test_interval_nll,color=colors,height=.65)
    ax.set_yticks(y,[LABEL[x]for x in metrics.model]);ax.invert_yaxis();ax.set_xlabel('测试集区间负对数似然（低更好；同一批游戏）')
    ax.set_title(f'首周信息对条件估计销量区间的预测 | 测试 {metrics.test_n.iloc[0]:,} 款')
    ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
    for i,x in enumerate(metrics.test_interval_nll):ax.text(x+.005,i,f'{x:.4f}',va='center',fontsize=9)
    ax.set_xlim(0,float(metrics.test_interval_nll.max())*1.16)
    fig.text(.02,.01,'目标为第三方月度估计的条件包围；不是独立实售误差。',fontsize=9,color='#475569')
    save('interval_model_comparison')
    summaries=json.loads((OUT/'all_experiment_summaries.json').read_text());points=[]
    for s in summaries:
        if s['status']!='completed': continue
        records=json.loads((OUT/s['scenario']/'paired_comparisons.json').read_text());r=next(x for x in records if x['model']=='full');points.append((s,r))
    fig,ax=plt.subplots(figsize=(9.4,max(5.2,1.7+.40*len(points))));ys=np.arange(len(points))
    for i,(s,r) in enumerate(points):
        x=r['interval_nll_difference'];lo,hi=r['interval_nll_difference_bootstrap95'];ax.errorbar(x,i-.09,xerr=[[max(0,x-lo)],[max(0,hi-x)]],fmt='o',color='#285d8f',capsize=3,label='按游戏重抽样'if i==0 else None)
        mlo,mhi=r.get('month_cluster_bootstrap95',[None,None])
        if mlo is not None:
            ax.errorbar(x,i+.09,xerr=[[max(0,x-mlo)],[max(0,mhi-x)]],fmt='s',color='#b66b32',capsize=3,markersize=4,label='按发行年月整块重抽样'if i==0 else None)
    ax.set_yticks(ys,[SCENARIO[s['scenario']]+f"（n={s['test_n']:,}）"for s,r in points]);ax.invert_yaxis();ax.axvline(0,color='#64748b',lw=1);ax.set_xlabel('全特征 − 基准：区间负对数似然差（负值为改善）');ax.set_title('同一情景内的配对比较与敏感性',pad=32)
    ax.legend(frameon=False,ncol=2,loc='lower center',bbox_to_anchor=(.5,1),fontsize=8)
    fig.text(.02,.01,'横线为固定模型的 bootstrap 95% 区间；未覆盖跨月依赖、估计器、日期与文本测量误差。',fontsize=8.5,color='#475569')
    save('interval_sensitivity_comparison')
    paired={r['model']:r for r in json.loads((OUT/'main_all_widths_complete/paired_comparisons.json').read_text())}
    fig,ax=plt.subplots(figsize=(8.5,4.6));names=['reviews_only','plus_playtime','plus_pain','full'];pos=np.arange(4)
    lower=[paired[x]['true_log_mae_difference_identified_lower']for x in names];upper=[paired[x]['true_log_mae_difference_identified_upper']for x in names]
    ax.hlines(pos,lower,upper,color='#285d8f',linewidth=5,alpha=.7);ax.scatter(lower,pos,color='#285d8f',marker='|',s=100);ax.scatter(upper,pos,color='#285d8f',marker='|',s=100)
    ax.axvline(0,color='#64748b',lw=1)
    ax.set_yticks(pos,[LABEL[x]for x in names]);ax.invert_yaxis();ax.set_xlabel('模型 − 基准：潜在估计目标对数 MAE 差的可行范围');ax.set_title('共享同一潜在估计目标的配对误差差界')
    fig.text(.02,.01,'由两模型共享每款条件区间内的同一目标推导；负值为改善，此范围不是置信区间。',fontsize=8.5,color='#475569')
    save('identified_error_bounds')
    current_file=HERE/'actual_income_current_snapshot/current_verified_basegame_complete_predictions.csv'
    if current_file.exists():
        actual=pd.read_csv(current_file);fig,ax=plt.subplots(figsize=(11,5));pos=np.arange(len(actual));width=.15
        bars=[(-2*width,'reported_R31_60_usd','财报报告值','#475569'),(-width,'baseline_prediction_usd','基准','#285d8f'),(0,'plus_playtime_prediction_usd','加时长','#5c8fb3'),(width,'plus_pain_prediction_usd','加痛点','#4c8a70'),(2*width,'full_prediction_usd','全特征','#b66b32')]
        for delta,col,label,color in bars:ax.bar(pos+delta,actual[col]/1000,width=width,label=label,color=color)
        ax.set_title(f'实际收入当前快照：{len(actual)} 次回溯预测，四组特征')
    else:
        actual=pd.read_csv(HERE/'actual_income/complete9_predictions.csv');fig,ax=plt.subplots(figsize=(9,4.6));pos=np.arange(len(actual));width=.24
        for delta,col,label,color in [(-width,'reported_R31_60_usd','财报报告值','#475569'),(0,'baseline_predicted_usd','基准预测','#285d8f'),(width,'plus_playtime_predicted_usd','加时长预测','#b66b32')]:
            ax.bar(pos+delta,actual[col]/1000,width=width,label=label,color=color)
        ax.set_title('独立实际收入：5 次小样本回溯预测')
    ax.set_yscale('log');ax.set_xticks(pos,actual.name,rotation=20,ha='right');ax.set_ylabel('第 31–60 天 Steam 毛收入（千美元，对数轴）');ax.legend(frameon=False,ncol=3,fontsize=9)
    fig.text(.02,.01,'同一发行集团的极小样本；源金额为千美元精度，非原第 8–60 天净销量目标。',fontsize=8.5,color='#475569')
    save('actual_income_predictions')

def table(df,cols,labels=None):
    labels=labels or cols
    lines=['| '+' | '.join(labels)+' |','| '+' | '.join(['---']*len(cols))+' |']
    for _,r in df.iterrows():
        vals=[]
        for c in cols:
            v=r[c]
            if isinstance(v,(float,np.floating)):v=f'{v:.4f}'
            vals.append(str(v))
        lines.append('| '+' | '.join(vals)+' |')
    return '\n'.join(lines)

def make_report():
    cohort=json.loads((OUT/'cohort_summary.json').read_text());s=json.loads((OUT/'main_all_widths_complete/experiment_summary.json').read_text());m=pd.read_csv(OUT/'main_all_widths_complete/model_metrics.csv');comp=json.loads((OUT/'main_all_widths_complete/paired_comparisons.json').read_text());full=next(x for x in comp if x['model']=='full');actual=json.loads((HERE/'actual_income/summary.json').read_text());all_s=json.loads((OUT/'all_experiment_summaries.json').read_text())
    month_pair=full.get('month_cluster_bootstrap95',[None,None]);full_month_ci=f'[{month_pair[0]:+.4f}, {month_pair[1]:+.4f}]'if month_pair[0] is not None else '月份块不足，未生成'
    m['信息']=m.model.map(LABEL)
    mainmetrics=table(m,['信息','test_interval_nll','test_log_mae_lower_bound','test_log_mae_upper_bound','concordance'],['首周信息','区间负对数似然','对数 MAE 可行下界','对数 MAE 可行上界','互不重叠区间对排序准确率'])
    sens=[]
    for item in all_s:
        if item['status']!='completed':continue
        rr=next(x for x in json.loads((OUT/item['scenario']/'paired_comparisons.json').read_text())if x['model']=='full')
        mlo,mhi=rr.get('month_cluster_bootstrap95',[None,None]);month_ci=f'[{mlo:.4f}, {mhi:.4f}]'if mlo is not None else '月份块不足'
        sens.append({'情景':SCENARIO[item['scenario']],'可分析游戏':item['n_games'],'测试游戏':item['test_n'],'似然差':rr['interval_nll_difference'],'游戏95%区间':f"[{rr['interval_nll_difference_bootstrap95'][0]:.4f}, {rr['interval_nll_difference_bootstrap95'][1]:.4f}]",'月份95%区间':month_ci,'月份块数':rr.get('test_release_month_blocks',0),'潜在点MAE差可行范围':f"[{rr['true_log_mae_difference_identified_lower']:.4f}, {rr['true_log_mae_difference_identified_upper']:.4f}]"})
    a=pd.DataFrame(actual['models']);qa_path=CODE_HERE/'pain_final_validation_audit.json';qa=json.loads(qa_path.read_text()) if qa_path.exists() else None
    overlap_path=OUT/'annotation_game_split_summary.json';overlap=json.loads(overlap_path.read_text())if overlap_path.exists()else None
    overlap_note=(f"词典开发的 68 个游戏中，{overlap['development_games_in_main_test']} 个进入主机器学习测试集合；最终只验收、未用于改规则的 60 个游戏中，{overlap['final_validation_games_in_main_test']} 个进入该测试集合。逐游戏训练/验证/测试交集已保存。开发阶段没有使用销量目标；若主测试交集非零，另按原日历切点排除全部 68 个开发游戏作敏感性，不以其结果改变主模型。"if overlap else '词典标注游戏与模型切分交集尚待核对。')
    replacement_path=OUT/'early_paid_replacement_inputs/replacement_summary.json';replacement_note=''
    if replacement_path.exists():
        rr=json.loads(replacement_path.read_text())
        replacement_note=f"更早持续付费可玩日期情景来自 {rr['bounded_source_audit_games']} 款的有界来源审查。该情景先移除主组中 {rr['old_official_main_rows_removed']} 条已核需换锚的旧行；其中 {rr['original_main_games_with_new_usable_window']} 款换入可用新窗，另有 {rr['newly_analyzable_games_after_reanchor']} 款原不在主组但新窗合格，{rr['removed_without_usable_replacement']} 款去旧后未能补入。没有把旧新窗口叠成两个游戏，没有用旧窗填补缺历史包围。EA、持续高级版提前体验和更早限时 beta/backer 接触分别保留；持续可玩日仍不等于全球最早首次付费已核。该情景不与 provider 追加情景混合，官方日期主结果保持独立。"
    pain_quality='最终词典独立验证尚待合并，不能据此宣称测量已经验证。'
    if qa:
        qq=[]
        for key,label in [('tech','技术痛点'),('content','内容痛点')]:
            z=qa[key];matrix=z['confusion_matrix_true_0_1_pred_0_1']
            qq.append({'类别':label,'AI共识阳性':z['consensus_positive_n'],'真阳性':matrix[1][1],'误报':matrix[0][1],'漏报':matrix[1][0],'精确率':z['dictionary_precision'],'召回率':z['dictionary_recall'],'F1':z['dictionary_f1'],'原始AI一致率':z['AI_interrater_agreement']})
        pain_quality=table(pd.DataFrame(qq),list(qq[0]))+'\n\n技术 F1 对两位原始独立标签分别为 '+f"{qa['tech']['annotation_sensitivity']['analysis_AI_raw']['f1']:.3f} / {qa['tech']['annotation_sensitivity']['root_AI_raw']['f1']:.3f}"+'，内容 F1 分别为 '+f"{qa['content']['annotation_sensitivity']['analysis_AI_raw']['f1']:.3f} / {qa['content']['annotation_sensitivity']['root_AI_raw']['f1']:.3f}"+'。较高精确率不抵消漏识别：技术与内容仍分别漏掉 9/26 和 16/37 个 AI 共识阳性。无模型增益不能反推真实痛点没有信息；高 AI 一致率也不能替代独立人工金标准。'
    current_path=HERE/'actual_income_current_snapshot/summary.json';current_section=''
    if current_path.exists():
        current=json.loads(current_path.read_text());cc=pd.DataFrame(current['models']);cm=cc[cc.scenario=='current_verified_basegame_complete'];cmfull=cm[cm.model=='full'].iloc[0]
        cnames={'current_verified_basegame_complete':'当前已核主组','fixed9_main':'旧固定9款复现','fixed11_near_complete':'固定11款','fixed12_earlier_alpha_sensitivity':'含早期Alpha争议','fixed12_plus_911_scope_sensitivity':'再含911范围争议'}
        show=cc[cc.scenario!='fixed11_near_complete'].copy();show['情景']=show.scenario.map(cnames);show['模型']=show.model.map(LABEL)
        current_section=f'''### 统一当前快照：补齐痛点后的四模型检验

旧 9 款结果保留。新版本使用同批官方首周存续评论汇总、稳定三语负评、发评时长和冻结 v3 痛点规则，比较基准、加时长、加痛点及全特征。当前主组按已核首次公开付费日、本体收入范围、收入无冲突及本轮特征完整度纳入，实际为 **{int(cmfull.matched_complete_games)} 款、{int(cmfull.test_games)} 次测试**，没有永久锁在旧 9 款。原正评正文少一条不再阻止使用完整官方汇总。

{table(show,['情景','模型','matched_complete_games','test_games','log_mae','minus_baseline_log_mae','better_games_than_baseline'],['范围','首周信息','纳入款数','测试数','对数MAE','相对基准差','改善款数'])}

当前主组全特征相对基准的对数 MAE 差为 {cmfull.minus_baseline_log_mae:+.4f}，配对游戏重抽样区间为 [{cmfull.paired_bootstrap95[0]:+.4f}, {cmfull.paired_bootstrap95[1]:+.4f}]。由于只有 {int(cmfull.test_games)} 个测试案例、同一发行集团且源发布时间晚，这一结果只作小样本回溯探索。

新的基准评分分母是全部当前存续首周购买评论；旧快照使用首周后未编辑的全部评论子样本。两版本的数字变化不能单独归因于模型进步。911 Operator 只有公开 Steam 发行日期，较早付费 Alpha 与可能 DLC 收入口径未完全解决，故仅在争议敏感性中出现，不能混入主组。911 还存在报表版本差异：早期报告第 60 天为 779 千美元，后期 2021H1 报告为 982 千美元。本情景只用同份后期报告的 817/982 千美元计算第 31–60 天 165 千美元，不跨报告拼接，也不取平均；逐款结果保留源版本冲突及训练是否含该冲突游戏的标记。
'''
    external_section=''
    external_path=HERE/'external_net_sales/summary.json'
    if external_path.exists():
        external=json.loads(external_path.read_text());ep=pd.read_csv(HERE/'external_net_sales/case_predictions.csv');ec=pd.read_csv(HERE/'external_net_sales/paired_case_error_bounds.csv')
        erows=[]
        for _,r in ep.iterrows():
            target=f'{r.target_lower:,.0f}'if r.target_lower==r.target_upper else f'[{r.target_lower:,.0f}, {r.target_upper:,.0f}]'
            erows.append({'游戏':r['name'],'首周信息':LABEL[r.model],'训练款数':int(r.train_n),'披露目标份数':target,'预测份数':f'{r.prediction_units:,.1f}','log误差可行范围':f'[{r.log_abs_error_lower:.4f}, {r.log_abs_error_upper:.4f}]'})
        crows=[]
        for _,r in ec.iterrows():
            crows.append({'游戏':r['name'],'扩展模型':LABEL[r.model],'相对基准log误差差范围':f'[{r.log_abs_error_difference_lower:+.4f}, {r.log_abs_error_difference_upper:+.4f}]'})
        external_source_link=Path(os.path.relpath(CODE_HERE.parent/'qa/external_net_sales_cases.csv',HERE)).as_posix()
        external_section=f'''## 三款独立净售外部案例：逐案转移检验

原研究已有但未进入大样本训练的三款净售证据，本轮也实际用于预测评价。三款均不在 15,161 款历史编号框；源表有 {external['n_point_targets_in_source_table']} 条点目标与 {external['n_source_interval_targets']} 条图区间，不是三条同等精确、同口径已核时区的真值。原图、原文或继承核验状态逐行保留在 [外部来源表]({external_source_link})。

每款分别使用其首周预测时点前两个右包围观察都已成熟的历史主组训练，所有填补与标准化在该款训练内拟合，α 固定为 1，四组特征完全相同。尤其 Alchemistry 的 2022 年案例没有使用 2022 年之后才可构造的标签。三款始终从所有训练中排除，不能根据三款结果选择变量或正则参数。

{table(pd.DataFrame(erows),list(erows[0]))}

{table(pd.DataFrame(crows),list(crows[0]))}

误差差为扩展模型减基准；整个范围小于 0 才能说在所给源区间内该款的点误差较小，范围跨 0 则不能对所有潜在取值排序。这里逐案报告，不计算具有总体代表性的三款平均增益、置信区间或 p 值。

训练标签仍是第三方估计区间，外部评价标签是开发者披露的实际净售点或图读区间，因此包含目标定义、游戏类型和时期的外推。来源销售日结时区没有因此变得已知，Alchemistry 的日期约 ±1 日不确定性也仍在源区间内。评论使用后来取得的存续快照，这不是当时可实施的实盘回测。短流程游戏发评时少于两小时可以是正常完成体验，不能将这一变量自动解释成弃玩率。

'''
    text=f'''# 全量历史区间实验与独立实际收入探索

## 本轮完成了哪些研究

在完整 {cohort['all_history_games']:,} 款历史编号框中，对齐官方 UTC 日历首周、已有历史条件区间和实采评论后，主辅助实验实际纳入 **{s['n_games']:,} 款游戏**。最终测试为按发行日期留出的 **{s['test_n']:,} 款**，最终训练 {s['train_n']:,} 款。所有游戏级预测、切分、训练系数与来源哈希均已保存。

该实验预测的是原第 8–60 天窗口的**第三方估计销量条件区间**；没有将月度插值或区间中点伪装成真实点值。原 38 款每日估计端点试验与独立财报收入辅助线分别保存。原题 5,000 款精确端点实验是否达标不能用本实验数量代替。

另一项独立实证使用官方财报的第 31–60 天 Steam 毛收入，完成 9 款严格主样本、11 款近完整敏感性与 12 款较宽日期情景的滚动探索。它是实际收入，单位和窗口都不同于原净售份数。

## 数据与字段

主表有 {cohort['main_zero_reviews']:,} 款首周明确零评论、{cohort['main_zero_negative']:,} 款零差评；它们保留在对应预测总体。时长变量可定义的有 {cohort['main_playtime_defined']:,} 款，痛点词典比例可定义的有 {cohort['main_pain_defined']:,} 款，其中至少 3 条稳定三语负评的有 {cohort['main_pain_text_at_least3']:,} 款。零差评的时长与痛点比例仍为缺失，不伪造为 0；模型内由训练集填补并加入缺失标记。

正文为空串、纯空白或缺失的负评不赋无痛点标签，也不进入痛点分母；它们的发评时长可以保留。主组共有 {cohort.get('main_pain_missing_blank_records',0):,} 条此类原本时间/语言合格的记录。编排器分别核对全部稳定三语条数与非空正文条数，最终分类器规则保持冻结。

日期与时长诊断还发现，主组 {cohort.get('main_games_with_playtime_above7d',0):,} 个游戏中有 {cohort.get('main_playtime_records_above7d',0):,} 条合格负评的发评时累计时长超过 10,080 分钟，即七天。这可能与更早 EA/付费或测试接触、时长记账、当前正式版日期等有关，不能仅凭阈值判定数据错误。主特征保留原值；另在相同日历切点下排除存在此现象的整款游戏作敏感性。声明的官方日期窗口不等于每款全球首次付费已经得到证实。

负评取回不完整或索引不一致的 {cohort['negative_partial_excluded_from_main']:,} 款不进入主比较，另作包含它们的敏感性。全部 15,161 历史编号仍在逐字段状态表，不因没进入模型而消失。2013-11-25 之前的早期评论制度不同，原始目录保留，主可比协议从该日期开始。Valve 一手公告说明旧 Recommendations 可由用户选择转换为公开 Reviews，因此更早首周的当前零值不可简单解释为当时无口碑。[Valve 公告](https://store.steampowered.com/oldnews/11953)

## 实验怎样避免明显时间错配

主测试从 **{s['test_cut'][:10]}** 开始，验证从 {s['validation_cut'][:10]} 开始。对同日发行游戏不拆分。训练样本的两个销量右包围观察时间必须早于测试首个首周预测时点；最后训练标签右包围最晚为 {s['max_training_right_bracket']}，测试首个预测时点为 {s['first_test_forecast']}。

这比只检查“上市满 60 天”更严格，因为月度包围可能到第 80–95 天才齐。全部填补、标准化、正则参数选择均在训练或验证阶段完成，测试不参与调参。历史档案与评论是后来取得，仍不能称为当时冻结快照回测，估计器后修订和评论存续选择继续存在。

模型最大化整个销量区间的概率，以离散计数单元处理零宽区间，加入 L2 正则；使用数值稳定 log-CDF。技术实现和解析梯度已核查。区间删失似然是明确的工作模型，不证明区间粗化机制随机，也不证明对真实销量无偏。[SciPy 区间似然说明](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.rv_continuous.fit.html)

## 主实验结果

所有模型使用同一批测试游戏，越低的区间负对数似然代表对现有条件区间更高的概率兼容。

{mainmetrics}

全特征与“评论数＋好评率”基准的平均区间负对数似然差为 **{full['interval_nll_difference']:+.4f}**，配对游戏 bootstrap 95% 区间为 **[{full['interval_nll_difference_bootstrap95'][0]:+.4f}, {full['interval_nll_difference_bootstrap95'][1]:+.4f}]**。负值表示该指标改善，正值表示变差。{full['interval_nll_better_games']:,}/{full['test_n']:,} 款的区间似然改善。

该重抽样固定已训练模型、仅重抽同一测试集合的游戏；区间不包含重新训练与调参的不确定性，也不覆盖来源估计、日期和文本存续误差。

针对同月发行游戏可能相关，另按发行年月整块重抽样，仍以每次抽中的全部游戏总差值除以总游戏数计算均差。主情景有 {full.get('test_release_month_blocks',0)} 个发行月份块，全特征相对基准的对应区间为 {full_month_ci}。它作为预先声明的辅助不确定性并列报告，不替代游戏区间，也不覆盖跨月依赖或训练不确定性。

区间宽度影响指标解释：测试集中 {s['zero_lower_fraction_test']:.1%} 的下界为 0，区间宽度中位数为 {s['median_interval_width_test']:,.0f} 份估计销量；{s['zero_width_fraction_test']:.1%} 在单调累计假设下为零宽包围。零宽不等于新增真实精确观察。落在宽区间内并不能证明预测接近实际值。

如果每款潜在估计点值只能确定在所给条件区间里，全特征相对基准的潜在点对数 MAE 差只能确定在 **[{full['true_log_mae_difference_identified_lower']:+.4f}, {full['true_log_mae_difference_identified_upper']:+.4f}]**。若此范围跨 0，就不能断言潜在点误差改善，哪怕区间似然更好。该范围刻画的是条件区间内未观察到的估计目标，不是已核实的实际销售真值。

![主模型比较](figures/interval_model_comparison.png)

## 预先列出的敏感性

每行情景内基准和全特征使用相同测试游戏。不同情景的目标宽度和总体不同，不能跨行比较原始似然大小，只比较各自的模型差。

{table(pd.DataFrame(sens),list(pd.DataFrame(sens).columns))}

UTC−12 至 UTC＋14 包络仅扩大历史钟面日期的不确定范围，评论仍固定在官方 UTC 首周。它是时钟假设敏感性，不能证明真实源时区。首次日期同日与非 EA 标记子集是附加诊断，不反过来按日期差删除总数据。

provider 补充在官方主结果之外，按事前固定的 52 款较少日期内部冲突候选，分别采用打印精度的中心、最早和最晚日期独立重算目标及评论。每个情景中每款最多一行，沿用主模型日历切点；未把同一游戏的多个窗口扩成多个独立样本，也未按测试表现选择日期。6 款日期冲突或精度范围无法完整包围的额外游戏只保留诊断。

{replacement_note}

![敏感性比较](figures/interval_sensitivity_comparison.png)

## 痛点变量究竟测到了什么

最终采用透明规则弱标注 v3。技术类覆盖运行/性能/输入/网络/存档/渲染等故障投诉；内容类覆盖玩法、叙事、节奏、内容量、平衡和本地化等投诉。两类可同时命中。它不是完整的语义理解，更不是人工真值。

旧词典代码未恢复，所以本轮明确建立新版本，不冒称原词典完全复现。前两批 120 条作开发/诊断；最后另抽 60 个未出现过的游戏，每款随机一条稳定三语负评，词典在抽样前冻结、验证后不再修改。两名审阅者均为 AI；原始独立判定及共识保留。该验证总体是当时已采集的可用评论池，不能推广为全 Steam 或全部最终文本的误差率。

{pain_quality}

{overlap_note}

![可识别误差范围](figures/identified_error_bounds.png)

## 独立实际收入探索

目标是已报告第 31–60 天毛收入，原始表以千美元报告。训练固定岭正则 α=1，按日期逐款滚动，每次至少 4 个更早、名义第 60 天已成熟游戏。源报告实际发布时间比模拟预测晚；因此这是回溯探索，不是当时可实施的预测纪录。

{table(a,['cohort','eligible_n','test_n','baseline_log_mae','plus_playtime_log_mae','log_mae_difference','improved_games'],['情景','入选','测试','基准对数MAE','加时长对数MAE','差值','改善款数'])}

严格 9 款形成 5 次测试：加入时长后全部 5 次的对数误差都更大。11 款近完整版本只增加两款各缺一条评论的游戏；12 款宽版本另含 Infection Free Zone 的早期付费 Alpha 日期冲突。这里没有把 12 款全部描述成只有分页缺失。

该小样本结果支持“这些既定变量和当前拟合方法没有在这批收入案例上带来改善”，不能证明时长普遍无用，更不能当作原第 8–60 天净售份数的泛化检验。

{current_section}

![实际收入逐款预测](figures/actual_income_predictions.png)

{external_section}

## 解释边界和交付

Gamalytic 估计方法本身使用评论、评分、玩家时长等公开信号。拿同类信号预测其输出有机械相关风险；大样本改善仍需独立实际销量验证。[Gamalytic 方法](https://gamalytic.com/about) 月度来源带 Action 类型筛选，公开披露收入来自单一发行集团，不能声称代表全部游戏市场。

时长与痛点只覆盖满足时间、语言和购买条件的负评，文本存续、语言构成和负评人数都影响这些特征是否可定义。扩展模型同时获得新增变量的训练期缺失标记；即使有预测改善，也不能将其全部解释为某种痛点的独立信息，更不能识别痛点对收入的因果效应。

完整复算目录提供每款字段状态、每条痛点规则命中、模型系数、训练/验证/测试名单、逐游戏预测、配对差与图表。该交付完成的是上述明确目标的辅助实证，不会以目录数或区间数替代 5,000 款原精确实验。
'''
    (HERE/'RESEARCH_RESULTS_ZH.md').write_text(text,encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--analysis-output-root',type=Path,default=HERE)
    arguments=parser.parse_args()
    HERE=arguments.analysis_output_root.resolve();OUT=HERE/'outputs';FIG=HERE/'figures'
    make_figures();make_report()
