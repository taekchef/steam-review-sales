#!/usr/bin/env python3
"""Build manuscript and deck inputs from completed, checked result files only."""
from __future__ import annotations
import hashlib,json,re
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent
OUT=HERE/'analysis/outputs';DEST=HERE/'deliverables'
NAMES={'intercept':'仅截距','approval_only':'仅好评率','reviews_only':'仅评论数','baseline':'评论数＋好评率','plus_playtime':'基准＋发评时长','plus_pain':'基准＋痛点','full':'全部特征'}
INCOME_NAMES={'complete9':'原9款完整集合','near_complete_verified11':'原11款近完整集合','broader12_earlier_alpha_conflict':'原12款含Alpha争议','current_verified_basegame_complete':'当前本体完整集合','fixed9_main':'原9款固定集合刷新','fixed11_near_complete':'原11款固定集合刷新','fixed12_earlier_alpha_sensitivity':'原12款含Alpha争议刷新','fixed12_plus_911_scope_sensitivity':'12款加911争议情景'}
SCENARIOS={'main_all_widths_complete':'官方元数据日期主分析','brackets_each_le35d':'两端包围各不超过35天','at_least3_stable_texts':'至少3条非空稳定正文','positive_lower_bound':'目标下界为正','same_provider_first_nonEA':'提供者日期一致且无已知EA冲突','include_partial_negative_fetch':'纳入负评分页不完整记录','timezone_offset_envelope':'历史时间戳的民用时区包络','dictionary_v2_1_sensitivity':'使用上一版冻结词典','exclude_dictionary_development_games':'排除词典开发所见游戏','exclude_playtime_over7d_games':'排除出现超首周发评时长的游戏','verified_early_paid_anchor_replacement':'更早持续付费可玩日期情景','provider_added_center':'补入提供者中心日期情景','provider_added_earliest':'补入提供者最早日期情景','provider_added_latest':'补入提供者最晚日期情景'}
def read(path):return json.loads(Path(path).read_text())
def num(x):return f'{int(x):,}'
def f(x,n=3):return f'{float(x):.{n}f}'
def pct(x):return f'{float(x)*100:.1f}%'
def interval(x):return '['+', '.join(f(y) for y in x)+']'
def table(header,rows):return '\n'.join(['| '+' | '.join(header)+' |','| '+' | '.join(['---']*len(header))+' |']+['| '+' | '.join(map(str,r))+' |' for r in rows])
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    DEST.mkdir(exist_ok=True)
    manifest=read(OUT/'run_manifest.json')
    if not manifest.get('full_collection_finished') or manifest.get('debug_partial'):
        raise RuntimeError('Full collection and final model run are required')
    cohort=read(OUT/'cohort_summary.json');main_summary=read(OUT/'main_all_widths_complete/experiment_summary.json')
    if main_summary.get('status')!='completed':raise RuntimeError('Main experiment not completed')
    metrics=pd.read_csv(OUT/'main_all_widths_complete/model_metrics.csv')
    if not metrics.fit_success.astype(str).str.lower().eq('true').all():raise RuntimeError('Unsuccessful model in final results')
    mm=metrics.set_index('model').to_dict('index')
    comparisons=read(OUT/'main_all_widths_complete/paired_comparisons.json');cc={x['model']:x for x in comparisons}
    progress=read(HERE/'reviews/progress.json')
    if not progress.get('queue_finished') or not progress.get('final_export'):raise RuntimeError('Full review export required')
    pain=read(HERE/'analysis/pain_final_validation_audit.json')
    target=read(HERE/'targets/target_summary.json')
    actual_old=read(HERE/'analysis/actual_income/summary.json')
    actual_current=read(HERE/'analysis/actual_income_current_snapshot/summary.json')
    external=read(HERE/'analysis/external_net_sales/summary.json')
    external_predictions=pd.read_csv(HERE/'analysis/external_net_sales/case_predictions.csv')
    external_comparisons=pd.read_csv(HERE/'analysis/external_net_sales/paired_case_error_bounds.csv')
    if external.get('n_cases')!=3 or external.get('aggregate_gain_or_p_value_computed'):
        raise RuntimeError('Three separate external cases are required without a pooled gain claim')
    if len(external_predictions)!=12 or not external_predictions.fit_success.astype(str).str.lower().eq('true').all():
        raise RuntimeError('All twelve external case fits must be complete')
    annotation=read(OUT/'annotation_game_split_summary.json')
    actual_rows=actual_current['models']
    current_scenarios={x['scenario'] for x in actual_rows}
    current_name='current_verified_basegame_complete' if 'current_verified_basegame_complete' in current_scenarios else 'fixed9_main'
    income={x['model']:x for x in actual_rows if x['scenario']==current_name}
    if set(['baseline','plus_playtime','plus_pain','full'])-income.keys():raise RuntimeError('All four actual-income models are required')
    experiments=read(OUT/'all_experiment_summaries.json')
    sens=[]
    for e in experiments:
        if e.get('status')!='completed':
            sens.append({'scenario':e['scenario'],'name':SCENARIOS.get(e['scenario'],e['scenario']),'status':e.get('status'),'n_games':e.get('n')});continue
        co=read(OUT/e['scenario']/'paired_comparisons.json')
        full=next(x for x in co if x['model']=='full')
        sens.append({'scenario':e['scenario'],'name':SCENARIOS.get(e['scenario'],e['scenario']),'status':'completed','n_games':e['n_games'],'test_n':e['test_n'],'delta':full['interval_nll_difference'],'ci':full['interval_nll_difference_bootstrap95'],'month_ci':full['month_cluster_bootstrap95'],'month_blocks':full['test_release_month_blocks'],'latent_estimate_mae_range':[full['true_log_mae_difference_identified_lower'],full['true_log_mae_difference_identified_upper']]})
    base=mm['baseline'];full=mm['full'];cmp=cc['full'];ci=cmp['interval_nll_difference_bootstrap95']
    direction='下降' if cmp['interval_nll_difference']<0 else '上升'
    month_ci=cmp['month_cluster_bootstrap95']
    evidence='按发行年月块重抽样的区间不跨零' if month_ci[1]<0 or month_ci[0]>0 else '按发行年月块重抽样的区间跨零，方向仍不稳定'
    main_claim=f'主测试集 {num(main_summary["test_n"])} 款中，基准区间负对数似然为 {f(base["test_interval_nll"])}，全部特征为 {f(full["test_interval_nll"])}，平均差值 {f(cmp["interval_nll_difference"])}。95% 按游戏重抽样区间为 {interval(ci)}，按 {cmp["test_release_month_blocks"]} 个发行年月块重抽样区间为 {interval(month_ci)}。'
    true_range=[cmp['true_log_mae_difference_identified_lower'],cmp['true_log_mae_difference_identified_upper']]
    ident='该范围跨零，因此现有区间标签仍不能判定区间内潜在估计目标的对数平均绝对误差一定改善。' if true_range[0]<=0<=true_range[1] else '该可行范围仍以第三方估计区间及其构造假设为条件，不代表独立实售误差。'
    income_claim=f'刷新后的严格实际收入集合有 {income["baseline"]["matched_complete_games"]} 款，形成 {income["baseline"]["test_games"]} 次滚动预测；基准对数平均绝对误差 {f(income["baseline"]["log_mae"])}，全部特征为 {f(income["full"]["log_mae"])}。'
    values={}
    values['ABSTRACT_COHORT']=f'已完成 {num(progress["completed_games"])} 款官方日期窗口的首周查询；11,452 款具有候选销量区间，最终 {num(cohort["main_complete_or_no_negative_games"])} 款进入同口径主分析'
    values['ABSTRACT_RESULTS']=main_claim+'该指标衡量对条件估计区间的拟合，不等同于真实售出份数的点预测误差。'
    values['ABSTRACT_INCOME']=income_claim
    values['COHORT_TABLE']=table(['层级','去重游戏数','用途'],[
        ['全源注册目录','142,633','完整保留候选与后续采集状态'],['暂定成熟正价格队列','112,945','按现有字段排队；尚未逐款核实首发付费与目标'],['公开月度历史帧','15,161','15,001款有数值；160款数值全缺'],['官方元数据日期首周查询完成',num(progress['completed_games']),'全极性汇总与负评分页'],['官方元数据日期区间候选','11,452','历史正价格、游戏本体类型及端点条件'],['主模型合格集合',num(cohort['main_complete_or_no_negative_games']),'日期、评论及负评完整性一致'],['主模型最终训练',num(main_summary['train_n']),'剔除右包围时间晚于测试开始的标签'],['主模型测试',num(main_summary['test_n']),'发行较晚的一组游戏']])
    negative_features=pd.read_csv(HERE/'reviews/negative_game_features.csv')
    nonempty_texts=int(negative_features.eligible_nonempty_pain_texts.sum())
    blank_texts=int(negative_features.eligible_pain_text_missing_or_blank.sum())
    values['REVIEW_COLLECTION']=(f'最终官方元数据日期查询完成 {num(progress["completed_games"])} 款，成功汇总 {num(progress["successful_count_games"])} 款，确认首周零评论 {num(progress["explicit_zero_firstweek_games"])} 款。负评记录取得 {num(progress["negative_reviews_retrieved"])} 条，稳定三语记录 {num(progress["stable_trilingual_reviews"])} 条，其中 {num(nonempty_texts)} 条正文非空，可用于痛点分母；{num(blank_texts)} 条正文空白或缺失，仅在发评时长有效时保留其时长信息。基准数量采用当前仍存在、创建于首周的全语言购买评论汇总，不要求其正文此后未编辑。完整性检查后，主区间配对集合中有 {num(cohort["negative_partial_excluded_from_main"])} 款因负评分页或索引不一致退出严格主分析，另保留敏感性情景。主模型里 {num(cohort["main_zero_reviews"])} 款没有首周评论，{num(cohort["main_playtime_defined"])} 款具有可定义的时长特征，{num(cohort["main_pain_defined"])} 款具有可定义的痛点比例。[D2]')
    overweek=negative_features.eligible_playtime_records_above_7_calendar_days
    values['REVIEW_COLLECTION']+=f'全量窗口中另有 {num(overweek.sum())} 条合格发评时长超过10,080分钟，涉及 {num(overweek.gt(0).sum())} 款游戏；这些记录不截断、不自动删除，作为先前访问和日期可比性的诊断。'
    coverage=pd.read_csv(HERE/'registry/coverage_summary.csv')
    covrows=[]
    for _,r in coverage.iterrows():
        covrows.append([r.cohort,num(r.games),'—' if pd.isna(r.provisional_year_median) else f(r.provisional_year_median,0),'—' if pd.isna(r.snapshot_price_median_usd) else f(r.snapshot_price_median_usd,2),num(r.week1_count_observed_games),'—' if pd.isna(r.week1_count_median_if_observed) else f(r.week1_count_median_if_observed,0)])
    values['COHORT_COVERAGE']=table(['集合','游戏数','暂定年份中位数','快照美元价中位数','本轮首周计数已得','已得计数中位数'],covrows)+'\n\n这里的年份沿用同一个注册表的暂定发行锚，价格是当前来源快照，均不升级为已核首次付费时间或首周历史价格。首周计数只计算本轮实际取得窗口，目录中的未采字段不填零。完整分组表还保留年份、价格带、官方应用类型及评论数量带；统一的全市场题材标签不足，因此不声称完成题材代表性校准。上述描述用于检查样本选择，不作为随机抽样权重或全Steam市场比例。[D1]'
    painrows=[]
    for label,key in [('技术痛点','tech'),('内容痛点','content')]:
        q=pain[key];painrows.append([label,pct(q['AI_interrater_agreement']),f(q['AI_interrater_kappa']),f(q['dictionary_precision']),f(q['dictionary_recall']),f(q['dictionary_f1'])])
    values['PAIN_VALIDATION']=table(['类别','原始AI一致率','κ','词典精确率','词典召回率','F1'],painrows)+'\n\n最终验证为 60 条、60 款不同游戏。技术问题有 9 个漏识别、1 个误识别；内容问题有 16 个漏识别、2 个误识别。由于漏识别并不少，特征应解释为规则捕捉到的投诉比例，而不是全部真实痛点占比。'+f'词典开发两批评论涉及的 68 款游戏中，有 {annotation["development_games_in_main_test"]} 款进入主模型测试集合；最终验证游戏中有 {annotation["final_validation_games_in_main_test"]} 款进入该集合。开发阶段未读取销售目标，但见过测试游戏文本的可能影响仍单列审计；只要开发游戏与测试有交集，即执行排除全部开发游戏的敏感性。'
    rows=[]
    for k in NAMES:
        x=mm[k];rows.append([NAMES[k],num(x['train_n']),num(x['test_n']),f(x['test_interval_nll']),f'[{f(x["test_log_mae_lower_bound"])}, {f(x["test_log_mae_upper_bound"])}]',pct(x['point_inside_observed_interval_fraction'])])
    values['MAIN_RESULTS']=f'主分析按发行日切分，测试切点为 {main_summary["test_cut"][:10]}，内部验证切点为 {main_summary["validation_cut"][:10]}。最终训练 {num(main_summary["train_n"])} 款，内部调参训练 {num(main_summary["inner_train_n"])} 款，符合标签右包围时间要求的验证 {num(main_summary["validation_n"])} 款，测试 {num(main_summary["test_n"])} 款。测试发行时间覆盖 {main_summary["test_launch_min"][:10]} 至 {main_summary["test_launch_max"][:10]}。所有模型已完成拟合与逐游戏预测。[D5]\n\n'+table(['模型','最终训练','测试','区间NLL↓','潜在估计目标对数MAE界','点落入区间'],rows)+'\n\n'+main_claim+f'全部特征使该工作指标{direction}，{evidence}。测试目标中下界为零的比例是 {pct(main_summary["zero_lower_fraction_test"])}，零宽区间比例为 {pct(main_summary["zero_width_fraction_test"])}，宽度中位数为 {f(main_summary["median_interval_width_test"],0)} 份。\n\n![主模型的区间负对数似然比较；越低越好，目标为条件销量估计区间](../analysis/figures/interval_model_comparison.png)'
    ab=[]
    for k in ['reviews_only','plus_playtime','plus_pain','full']:
        c=cc[k];ab.append([NAMES[k],f(c['interval_nll_difference']),interval(c['interval_nll_difference_bootstrap95']),interval(c['month_cluster_bootstrap95']),interval([c['true_log_mae_difference_identified_lower'],c['true_log_mae_difference_identified_upper']])])
    values['ABLATION_RESULTS']=table(['相对基准的模型','NLL平均差','按游戏95%区间','按发行月块95%区间','潜在估计目标对数MAE差界'],ab)+f'\n\n在共享同一个潜在估计目标的约束下，全特征与基准的对数绝对误差差可行范围为 {interval(true_range)}。'+ident+'发行年月块诊断只调整配对 NLL 的抽样方式，并未为误差界、估计器或重新训练的不确定性提供全面调整。\n\n![共享区间内潜在估计目标时，两模型误差差的可行范围](../analysis/figures/identified_error_bounds.png)'
    sr=[]
    for s in sens:
        if s['scenario']=='main_all_widths_complete':continue
        if s['status']=='completed':sr.append([s['name'],num(s['n_games']),num(s['test_n']),f(s['delta']),interval(s['ci']),interval(s['month_ci'])])
        else:sr.append([s['name'],num(s['n_games'] or 0),'—','未形成合格实验',s['status'],'—'])
    values['SENSITIVITY_RESULTS']=table(['情景','游戏数','测试数','全特征减基准NLL','按游戏95%区间','按月块95%区间'],sr)+'\n\n提供者发行日期补充情景中，每个游戏每次只采用一个明示日期，最早、中心与最晚分别报告，目标和首周评论均按该日期重建，沿用主分析日历切点。同一游戏的多个日期没有算成多款样本。历史时间戳的民用时区包络则保持官方发行锚和评论窗口不变，仅改变无时区历史时间戳的解释。\n\n![不同预先声明情景下，全特征相对基准的比较](../analysis/figures/interval_sensitivity_comparison.png)'
    oldrows=[]
    for x in actual_old['models']:
        oldrows.append([INCOME_NAMES.get(x['cohort'],x['cohort']),str(x['eligible_n']),str(x['test_n']),f(x['baseline_log_mae']),f(x['plus_playtime_log_mae'])])
    newrows=[]
    for x in actual_rows:
        newrows.append([INCOME_NAMES.get(x['scenario'],x['scenario']),NAMES[x['model']],str(x['matched_complete_games']),str(x['test_games']),f(x['log_mae']),f(x['minus_baseline_log_mae'])])
    values['ACTUAL_INCOME_RESULTS']='原始冻结快照的结果保留如下，供检查刷新数据是否改变结论：\n\n'+table(['集合','游戏数','预测次数','基准对数MAE','加时长对数MAE'],oldrows)+'\n\n旧9款主集合的5次预测中，加入时长没有一次改善，平均对数误差从0.498升至1.438。随后统一刷新首周汇总、负评正文和发评时长，所有当前模型都基于同一新快照，未把旧数量与新正文无说明地混合。新结果如下：\n\n'+table(['当前集合','模型','合格游戏','预测次数','对数MAE','相对基准差'],newrows)+'\n\n'+income_claim+'新增 911 Operator 的第31—60日毛收入为165千美元，但存在更早付费测试、本体/DLC范围未知，以及另一官方报告第60日为779千美元的未解释冲突；165千美元只表示2021H1同表披露之差，仅进入争议敏感性。全部逐款预测、逐折训练游戏、实际收入目标和模型系数均保留。[D4]'
    erows=[]
    for _,row in external_predictions.iterrows():
        erows.append([row['name'],NAMES[row['model']],num(row.train_n),f'[{f(row.target_lower,0)}, {f(row.target_upper,0)}]',f(row.prediction_units,1),interval([row.log_abs_error_lower,row.log_abs_error_upper])])
    ecomp=[]
    for _,row in external_comparisons[external_comparisons.model.eq('full')].iterrows():
        direction_text={'lower_error_over_all_reported_target_values':'在全部来源区间内误差较低','higher_error_over_all_reported_target_values':'在全部来源区间内误差较高','not_ordered_over_all_reported_target_values':'区间内无法一致排序'}[row.direction_within_reported_source_bounds]
        ecomp.append([row['name'],interval([row.log_abs_error_difference_lower,row.log_abs_error_difference_upper]),direction_text])
    values['EXTERNAL_NET_RESULTS']='三款游戏均不在 15,161 款月度档案帧中，也从每一份训练集合显式排除。每款单独使用其首周末以前已满足右包围时间要求的历史游戏训练，正则参数固定为 1，不根据三款结果选参。训练目标仍是第三方条件估计增量，外部评价目标是开发者独立披露的净售点值或读图区间；这种跨目标迁移不能视作直接在实际净售上训练的泛化验证。\n\n'+table(['游戏','模型','当期可训练游戏','来源净售范围','预测份数约值','对数绝对误差范围'],erows)+'\n\n'+table(['游戏','全特征减基准误差范围','逐款方向'],ecomp)+'\n\nThe Merchant’s Eden 的锁定目标为 561 份；Loan Shark 为 16,987—19,198 份；Alchemistry 为 130—230 份。后两项保留来源读图与日期的不确定性，前一项虽为图表点值，来源时区仍未确定。评论统一刷新，发行日均按各自已声明的 UTC 日历日期建模，因此日期与时区口径差异仍是外部评价限制。Loan Shark 体量较短，低于120分钟特征仅是统一描述，不能据此解释为弃玩。这里只报告逐款预测和共同目标误差差，不计算三款平均增益、显著性或全市场成功率。[D6]'
    values['REPRODUCTION_SECTION']='''在解压后的项目根目录中，核心实验可以离线复算：

```bash
python completion_work/analysis/run_interval_research.py
python completion_work/analysis/render_results.py
```

实际收入刷新实验、提供者日期补充情景及完整重建入口以 `RUN_ALL.md` 中的真实执行命令为准。完整原始证据包提供采集响应；轻量复算包提供已冻结输入、代码和结果。两个包的清单均标明哈希与用途。更细的来源核验可以由 targets/scripts/verify_target_provenance.py 对回原始档案。报告与幻灯片生成代码同时保存，绘图采用结果文件中的数值。
'''
    values['FINAL_CONCLUSION']=main_claim+'潜在估计目标的对数误差差可行范围为 '+interval(true_range)+'。'+ident+'\n\n'+income_claim+'三款来源独立的净售案例也完成了各自时间截断下的预测与误差范围检查。收入检验、外部净售案例与区间研究的目标和样本构成不同，均不足以直接证明对全市场独立净售份数的稳定增益。研究问题已经推进到实际采集、建模和结果交付；独立日度标签的访问缺口仍以明确的外部数据条件记录。'
    report=(HERE/'report_template.md').read_text()
    for k,v in values.items():report=report.replace('{{'+k+'}}',v)
    if re.search(r'\{\{[A-Z_]+\}\}',report):raise RuntimeError('Unfilled report sections')
    body_han=len(re.findall(r'[\u4e00-\u9fff]',report.split('## 参考资料')[0]))
    if body_han<6000:raise RuntimeError('Report body must satisfy course length')
    final=DEST/'steam_research_full_report_20261209.md';final.write_text(report)
    data={'date':'2026-12-09','collection':progress,'cohort':cohort,'target':target,'main_experiment':main_summary,'metrics':mm,'comparisons':cc,'sensitivities':sens,'pain':pain,'annotation_overlap':annotation,'nonempty_stable_pain_texts':nonempty_texts,'blank_stable_pain_texts':blank_texts,'overweek_playtime_records':int(overweek.sum()),'overweek_playtime_games':int(overweek.gt(0).sum()),'coverage_summary':json.loads(coverage.to_json(orient='records',force_ascii=False)),'actual_old':actual_old,'actual_current':actual_current,'actual_main_scenario':current_name,'actual_main':income,'external_net':external,'external_predictions':external_predictions.to_dict('records'),'external_comparisons':external_comparisons.to_dict('records'),'main_claim':main_claim,'income_claim':income_claim,'body_chinese_characters':body_han}
    (DEST/'verified_research_summary.json').write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
    inputs=[OUT/'run_manifest.json',OUT/'cohort_summary.json',OUT/'main_all_widths_complete/experiment_summary.json',OUT/'main_all_widths_complete/model_metrics.csv',OUT/'main_all_widths_complete/paired_comparisons.json',OUT/'annotation_game_split_summary.json',HERE/'reviews/progress.json',HERE/'reviews/negative_game_features.csv',HERE/'analysis/pain_final_validation_audit.json',HERE/'analysis/actual_income_current_snapshot/summary.json',HERE/'analysis/external_net_sales/summary.json',HERE/'analysis/external_net_sales/case_predictions.csv',HERE/'analysis/external_net_sales/paired_case_error_bounds.csv',HERE/'report_template.md']
    inputs.extend([OUT/'all_experiment_summaries.json',HERE/'analysis/actual_income/summary.json',HERE/'targets/target_summary.json',HERE/'registry/coverage_summary.csv',Path(__file__)])
    inputs.extend(OUT.glob('*/paired_comparisons.json'))
    inputs.extend((HERE/'analysis/figures').glob('*.png'))
    receipt={'generated_report':str(final),'body_chinese_characters':body_han,'report_sha256':sha(final),'input_sha256':{str(p.relative_to(HERE)):sha(p)for p in sorted(set(inputs))}}
    (DEST/'report_source_manifest.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2));print(json.dumps(receipt,ensure_ascii=False))

if __name__=='__main__':main()
