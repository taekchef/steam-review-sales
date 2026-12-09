#!/usr/bin/env python3
"""Render research figures and a Chinese standalone result report offline."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE=Path(__file__).resolve().parent;OUT=HERE/'outputs';FIG=HERE/'figures'
LABEL={'intercept':'仅截距','approval_only':'仅好评率','reviews_only':'仅评论数','baseline':'评论数＋好评率','plus_playtime':'基准＋发评时长','plus_pain':'基准＋痛点词典','full':'基准＋时长＋痛点'}
SCENARIO={'main_all_widths_complete':'主情景：全部区间宽度','brackets_each_le35d':'两端包围均 ≤35 天','at_least3_stable_texts':'至少 3 条稳定三语负评','positive_lower_bound':'销量区间下界 >0','same_provider_first_nonEA':'首日同日、无 EA 或首次/正式版冲突','include_partial_negative_fetch':'包含负评取回不完整记录','timezone_offset_envelope':'历史时钟 UTC−12 至 UTC＋14 包络','dictionary_v2_1_sensitivity':'保守 v2.1 痛点词典'}
SCENARIO.update({'provider_added_center':'加 provider 首发中心日候选','provider_added_earliest':'加 provider 首发最早日候选','provider_added_latest':'加 provider 首发最晚日候选'})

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
    fig,ax=plt.subplots(figsize=(9,5.2));ys=np.arange(len(points))
    for i,(s,r) in enumerate(points):
        x=r['interval_nll_difference'];lo,hi=r['interval_nll_difference_bootstrap95'];ax.errorbar(x,i,xerr=[[max(0,x-lo)],[max(0,hi-x)]],fmt='o',color='#285d8f',capsize=3)
    ax.set_yticks(ys,[SCENARIO[s['scenario']]+f"（n={s['test_n']:,}）"for s,r in points]);ax.invert_yaxis();ax.axvline(0,color='#64748b',lw=1);ax.set_xlabel('全特征 − 基准：区间负对数似然差（负值为改善）');ax.set_title('同一情景内的配对比较与敏感性')
    fig.text(.02,.01,'横线为游戏 bootstrap 95% 区间；未覆盖估计器、日期、文本存续与词典测量误差。',fontsize=8.5,color='#475569')
    save('interval_sensitivity_comparison')
    pred=pd.read_csv(OUT/'main_all_widths_complete/test_game_predictions.csv')
    fig,ax=plt.subplots(figsize=(8.5,4.6));names=['baseline','plus_playtime','plus_pain','full'];pos=np.arange(4)
    lower=[float(metrics.set_index('model').loc[x,'test_log_mae_lower_bound'])for x in names];upper=[float(metrics.set_index('model').loc[x,'test_log_mae_upper_bound'])for x in names]
    ax.hlines(pos,lower,upper,color='#285d8f',linewidth=5,alpha=.7);ax.scatter(lower,pos,color='#285d8f',marker='|',s=100);ax.scatter(upper,pos,color='#285d8f',marker='|',s=100)
    ax.set_yticks(pos,[LABEL[x]for x in names]);ax.invert_yaxis();ax.set_xlabel('潜在真实 log(1＋估计份数) MAE 的可行范围');ax.set_title('区间数据能识别的误差范围')
    fig.text(.02,.01,'此范围由每款条件区间推导，不是置信区间；没有把中点当真值。',fontsize=9,color='#475569')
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
    m['信息']=m.model.map(LABEL)
    mainmetrics=table(m,['信息','test_interval_nll','test_log_mae_lower_bound','test_log_mae_upper_bound','concordance'],['首周信息','区间负对数似然','对数 MAE 可行下界','对数 MAE 可行上界','互不重叠区间对排序准确率'])
    sens=[]
    for item in all_s:
        if item['status']!='completed':continue
        rr=next(x for x in json.loads((OUT/item['scenario']/'paired_comparisons.json').read_text())if x['model']=='full')
        sens.append({'情景':SCENARIO[item['scenario']],'可分析游戏':item['n_games'],'测试游戏':item['test_n'],'似然差':rr['interval_nll_difference'],'95%区间':f"[{rr['interval_nll_difference_bootstrap95'][0]:.4f}, {rr['interval_nll_difference_bootstrap95'][1]:.4f}]",'真实MAE差可行范围':f"[{rr['true_log_mae_difference_identified_lower']:.4f}, {rr['true_log_mae_difference_identified_upper']:.4f}]"})
    a=pd.DataFrame(actual['models']);qa_path=HERE/'pain_final_validation_audit.json';qa=json.loads(qa_path.read_text()) if qa_path.exists() else None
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
    text=f'''# 全量历史区间实验与独立实际收入探索

## 本轮完成了哪些研究

在完整 {cohort['all_history_games']:,} 款历史编号框中，对齐官方 UTC 日历首周、已有历史条件区间和实采评论后，主辅助实验实际纳入 **{s['n_games']:,} 款游戏**。最终测试为按发行日期留出的 **{s['test_n']:,} 款**，最终训练 {s['train_n']:,} 款。所有游戏级预测、切分、训练系数与来源哈希均已保存。

该实验预测的是原第 8–60 天窗口的**第三方估计销量条件区间**；没有将月度插值或区间中点伪装成真实点值。原 38 款点估计试验和独立真实销量线仍独立保存。原题 5,000 款精确端点实验是否达标不能用本实验数量代替。

另一项独立实证使用官方财报的第 31–60 天 Steam 毛收入，完成 9 款严格主样本、11 款近完整敏感性与 12 款较宽日期情景的滚动探索。它是实际收入，单位和窗口都不同于原净售份数。

## 数据与字段

主表有 {cohort['main_zero_reviews']:,} 款首周明确零评论、{cohort['main_zero_negative']:,} 款零差评；它们保留在对应预测总体。时长变量可定义的有 {cohort['main_playtime_defined']:,} 款，痛点词典比例可定义的有 {cohort['main_pain_defined']:,} 款，其中至少 3 条稳定三语负评的有 {cohort['main_pain_text_at_least3']:,} 款。零差评的时长与痛点比例仍为缺失，不伪造为 0；模型内由训练集填补并加入缺失标记。

负评取回不完整或索引不一致的 {cohort['negative_partial_excluded_from_main']:,} 款不进入主比较，另作包含它们的敏感性。全部 15,161 历史编号仍在逐字段状态表，不因没进入模型而消失。2013-11-25 之前的早期评论制度不同，原始目录保留，主可比协议从该日期开始。Valve 一手公告说明旧 Recommendations 可由用户选择转换为公开 Reviews，因此更早首周的当前零值不可简单解释为当时无口碑。[Valve 公告](https://store.steampowered.com/oldnews/11953)

## 实验怎样避免明显时间错配

主测试从 **{s['test_cut'][:10]}** 开始，验证从 {s['validation_cut'][:10]} 开始。对同日发行游戏不拆分。训练样本的两个销量右包围观察时间必须早于测试首个首周预测时点；最后训练标签右包围最晚为 {s['max_training_right_bracket']}，测试首个预测时点为 {s['first_test_forecast']}。

这比只检查“上市满 60 天”更严格，因为月度包围可能到第 80–95 天才齐。全部填补、标准化、正则参数选择均在训练或验证阶段完成，测试不参与调参。历史档案与评论是后来取得，仍不能称为当时冻结快照回测，估计器后修订和评论存续选择继续存在。

模型最大化整个销量区间的概率，以离散计数单元处理零宽区间，加入 L2 正则；使用数值稳定 log-CDF。技术实现和解析梯度已核查。区间删失似然是明确的工作模型，不证明区间粗化机制随机，也不证明对真实销量无偏。[SciPy 区间似然说明](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.rv_continuous.fit.html)

## 主实验结果

所有模型使用同一批测试游戏，越低的区间负对数似然代表对现有条件区间更高的概率兼容。

{mainmetrics}

全特征与“评论数＋好评率”基准的平均区间负对数似然差为 **{full['interval_nll_difference']:+.4f}**，配对游戏 bootstrap 95% 区间为 **[{full['interval_nll_difference_bootstrap95'][0]:+.4f}, {full['interval_nll_difference_bootstrap95'][1]:+.4f}]**。负值表示该指标改善，正值表示变差。{full['interval_nll_better_games']:,}/{full['test_n']:,} 款的区间似然改善。

区间宽度影响指标解释：测试集中 {s['zero_lower_fraction_test']:.1%} 的下界为 0，区间宽度中位数为 {s['median_interval_width_test']:,.0f} 份估计销量；{s['zero_width_fraction_test']:.1%} 在单调累计假设下为零宽包围。零宽不等于新增真实精确观察。落在宽区间内并不能证明预测接近实际值。

如果每款潜在点值只能确定在所给条件区间里，全特征相对基准的真实对数 MAE 差只能确定在 **[{full['true_log_mae_difference_identified_lower']:+.4f}, {full['true_log_mae_difference_identified_upper']:+.4f}]**。若此范围跨 0，就不能断言实际点误差改善，哪怕区间似然更好。这里的“真实”仅指这个假设区间内未观察到的估计目标点，不是已核实的实际销售真值。

![主模型比较](figures/interval_model_comparison.png)

## 预先列出的敏感性

每行情景内基准和全特征使用相同测试游戏。不同情景的目标宽度和总体不同，不能跨行比较原始似然大小，只比较各自的模型差。

{table(pd.DataFrame(sens),list(pd.DataFrame(sens).columns))}

UTC−12 至 UTC＋14 包络仅扩大历史钟面日期的不确定范围，评论仍固定在官方 UTC 首周。它是时钟假设敏感性，不能证明真实源时区。首次日期同日与非 EA 标记子集是附加诊断，不反过来按日期差删除总数据。

![敏感性比较](figures/interval_sensitivity_comparison.png)

## 痛点变量究竟测到了什么

最终采用透明规则弱标注 v3。技术类覆盖运行/性能/输入/网络/存档/渲染等故障投诉；内容类覆盖玩法、叙事、节奏、内容量、平衡和本地化等投诉。两类可同时命中。它不是完整的语义理解，更不是人工真值。

旧词典代码未恢复，所以本轮明确建立新版本，不冒称原词典完全复现。前两批 120 条作开发/诊断；最后另抽 60 个未出现过的游戏，每款随机一条稳定三语负评，词典在抽样前冻结、验证后不再修改。两名审阅者均为 AI；原始独立判定及共识保留。该验证总体是当时已采集的可用评论池，不能推广为全 Steam 或全部最终文本的误差率。

{('最终验证结果见 pain_final_validation_audit.json：技术 F1='+format(qa['tech']['dictionary_f1'],'.3f')+'、内容 F1='+format(qa['content']['dictionary_f1'],'.3f')+'。精确率与召回率、混淆矩阵和逐条错误另存。') if qa else '最终词典独立验证尚待合并，不能据此宣称测量已经验证。'}

![可识别误差范围](figures/identified_error_bounds.png)

## 独立实际收入探索

目标是已报告第 31–60 天毛收入，原始表以千美元报告。训练固定岭正则 α=1，按日期逐款滚动，每次至少 4 个更早、名义第 60 天已成熟游戏。源报告实际发布时间比模拟预测晚；因此这是回溯探索，不是当时可实施的预测纪录。

{table(a,['cohort','eligible_n','test_n','baseline_log_mae','plus_playtime_log_mae','log_mae_difference','improved_games'],['情景','入选','测试','基准对数MAE','加时长对数MAE','差值','改善款数'])}

严格 9 款形成 5 次测试：加入时长后全部 5 次的对数误差都更大。11 款近完整版本只增加两款各缺一条评论的游戏；12 款宽版本另含 Infection Free Zone 的早期付费 Alpha 日期冲突。这里没有把 12 款全部描述成只有分页缺失。

该小样本结果支持“这些既定变量和当前拟合方法没有在这批收入案例上带来改善”，不能证明时长普遍无用，更不能当作原第 8–60 天净售份数的泛化检验。

{current_section}

![实际收入逐款预测](figures/actual_income_predictions.png)

## 解释边界和交付

Gamalytic 估计方法本身使用评论、评分、玩家时长等公开信号。拿同类信号预测其输出有机械相关风险；大样本改善仍需独立实际销量验证。[Gamalytic 方法](https://gamalytic.com/about) 月度来源带 Action 类型筛选，公开披露收入来自单一发行集团，不能声称代表全部游戏市场。

完整复算目录提供每款字段状态、每条痛点规则命中、模型系数、训练/验证/测试名单、逐游戏预测、配对差与图表。该交付完成的是上述明确目标的辅助实证，不会以目录数或区间数替代 5,000 款原精确实验。
'''
    (HERE/'RESEARCH_RESULTS_ZH.md').write_text(text,encoding='utf-8')

if __name__=='__main__':make_figures();make_report()
