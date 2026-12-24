import fs from 'node:fs/promises';
import path from 'node:path';
import {makeDeck,addSlide,text,box,table,bars,C,notes,saveDeck} from './deck_lib.mjs';

const root=path.resolve('completion_work');
const data=JSON.parse(await fs.readFile(path.join(root,'deliverables/verified_research_summary.json'),'utf8'));
if(!data.collection.queue_finished||!data.collection.final_export)throw Error('Final completed data are required');
const d=makeDeck(),p=data.pain,m=data.metrics,c=data.comparisons,e=data.main_experiment,q=data.cohort;
const num=x=>Number(x).toLocaleString('en-US');const f=(x,n=3)=>{const v=Number(x);if(n===3&&Math.abs(v)>0&&Math.abs(v)<.01)n=Math.min(6,Math.max(n,Math.ceil(-Math.log10(Math.abs(v)))+2));return v.toFixed(n);};
const ci=a=>'['+a.map(x=>f(x)).join(', ')+']';
const tableSlides=[],chartSlides=[],chartSources={};let charts=0;
const noteSource=(slide,cues,sources)=>{slide.speakerNotes.text=notes({cues,sources});};
const add=(title,sub,source,cues=[])=>addSlide(d,title,sub,source,cues);
const addtable=(slide,values,widths,opt={})=>{tableSlides.push(d.p.slides.items.length);return table(slide,values,widths,opt);};
const addbars=(slide,categories,series,source,opt={})=>{chartSlides.push(d.p.slides.items.length);chartSources[`ppt/slides/charts/chart${++charts}.xml`]=source;return bars(slide,categories,series,opt);};

// 1 Cover
let s=d.p.slides.add();s.setLayout(d.cover);s.background.fill=C.white;
s.placeholders.getItem('title').text='表面好评率会骗人吗？';
s.placeholders.getItem('subtitle').text='基于 Steam 首周评论、发评时长与评论痛点\n的长尾销售预测';
text(s,'Research label','经济金融机器学习课程研究',90,80,1040,40,17,C.blue);
text(s,'Cover scope','全量历史区间实验 · 独立收入与净售案例检验',90,469,1050,44,19,C.ink);
text(s,'Cover date','2026 年 12 月 9 日',90,619,900,30,13,C.muted);
noteSource(s,['我们检验新增评论行为和文本特征是否带来样本外预测增益，不预设好评率一定会骗人。','报告中把月度估计区间、原日度估计试点和实际收入分别解释。'],['steam_research_full_report_20261209.md，摘要与第一节']);

// 2 Findings overview
const delta=c.full.interval_nll_difference;const stable=c.full.month_cluster_bootstrap95[1]<0||c.full.month_cluster_bootstrap95[0]>0;
const relativeNllChange=Math.abs(delta)/m.baseline.test_interval_nll;
const headline=stable?(delta<0?(relativeNllChange<.01?'新增特征的条件区间拟合改善很小':'新增特征改善了条件区间拟合'):'新增特征未改善条件区间预测'):'新增特征的区间预测增益仍不稳定';
s=add(headline,'结论以相同测试游戏、相同日期窗口和相同目标口径为条件','数据：全量模型与实际收入结果汇总');
addtable(s,[['研究证据','已完成结果'],['完整历史主研究',`${num(q.main_complete_or_no_negative_games)} 款；${num(e.test_n)} 款时间外测试`],['区间模型比较',`全特征减基准 NLL ${f(delta)}；月块95%区间 ${ci(c.full.month_cluster_bootstrap95)}`],['独立实际证据',`${data.actual_main.baseline.matched_complete_games} 款收入合格游戏、${data.actual_main.baseline.test_games} 次预测；另检验 3 款净售案例`],['结论边界','条件估计、毛收入、净售案例分别解释']],[290,846],{h:355,size:18});
noteSource(s,[data.main_claim,data.income_claim,'这里先汇报研究做到了什么，再讨论为什么这些结果仍受目标测量限制。'],['analysis/outputs/main_all_widths_complete/model_metrics.csv','analysis/outputs/main_all_widths_complete/paired_comparisons.json','analysis/actual_income_current_snapshot/summary.json']);

// 3 Population coverage
s=add('候选全部保留，可研究样本单独验收','5,000 没有成为停止采集的上限；目录数量也没有被算作训练行','数据：142,633 行总注册表与最终样本审计');
addtable(s,[['层级','去重编号','用途'],['全源候选','142,633','保留身份、来源与继续取数入口'],['暂定成熟正价队列','112,945','首发付费与游戏类型仍待逐款核实'],['公开月度历史帧','15,161','其中 15,001 个编号含数值历史'],['官方元数据日首周查询',num(data.collection.completed_games),'汇总、负评分页和完整性检查'],['条件区间候选','11,452','历史正价、游戏类型及端点条件'],['主模型集合',num(q.main_complete_or_no_negative_games),'评论与目标日期一致，负评完整']],[360,180,596],{h:397,size:17});
noteSource(s,['大部分候选没有已经取得的同口径销售目标。完整保留它们是为了继续扩展，不能当成模型已经使用。','主集合的具体排除原因和每个游戏的状态都可以从全量注册表查到。'],['registry/all_142633_candidates_with_final_status.parquet','targets/target_summary.json','analysis/outputs/cohort_summary.json']);

// 4 Targets
s=add('目标变量决定结果能回答什么','时间、单位和独立程度分别报告，避免把不同证据混入同一标签','来源：目标数据说明与发行商原始财报');
addtable(s,[['研究部分','目标窗口','测量含义'],['原 38 款试点','第 8—60 日','第三方日度累计估计之差'],['完整历史辅助研究','第 8—60 日','月度累计估计约束的条件区间'],['独立财报辅助研究','第 31—60 日','实际披露的 Steam 毛收入'],['3 款外部净售案例','第 8—60 日','开发者图表点值或读图区间']],[320,280,536],{h:332,size:18});
text(s,'Target interpretation','毛收入尚未扣除平台分成、当地税项与退款，也不等于售出份数。',74,588,1110,44,17,C.muted);
noteSource(s,['原题仍然希望检验独立实际售出份数。公开数据支持当前辅助研究及外部案例，但不能据此宣称原5,000款同窗口日度估计标签、或另建100—300款独立实售已经达标。','财报按千美元披露且舍入方法未知，换算美元不增加精度。'],['targets/README_TARGETS_ZH.md','PlayWay H1 2021，PDF第23页；actual_sources/playway_2021.pdf','qa/external_net_sales_cases.csv']);

// 5 Timing
s=add('首周结束预测后续，选定发行日作为第 1 天','主辅助情景采用官方发行元数据的 UTC 日期；首次付费性质仍未逐款证实','来源：发行锚审计与 Steam 官方评论接口');
box(s,'Feature window',72,269,132.5,69,C.blue);box(s,'Outcome window',204.5,269,1003.5,69,C.light);
text(s,'Feature window label','1—7 日',86,284,118,41,21,C.white,true);
text(s,'Outcome window label','8—60 日：目标销售增量',502,283,630,42,22,C.ink,true);
text(s,'Day anchor','所选发售日',72,225,185,34,16,C.muted);text(s,'Forecast anchor','建模预测时点',210,225,360,34,16,C.blue,true);
text(s,'Feature explanation','回溯取得的首周创建记录\n评论数、好评率\n负评发评时长、投诉内容',74,392,500,160,21,C.ink);
text(s,'Timing caution','日期审计\n修正 29 款未来 EA 退出日期误筛\n发行锚变动时重建评论及目标窗口',659,392,548,160,21,C.ink);
noteSource(s,['时间条按7天与53天的相对长度绘制。','发评时长是发表评价当时的记录分钟数，不用今天累计的总时长。','修正未来计划退出EA被误认成已退出的问题，并没有把未知首次日期强行确认。'],['targets/ea_false_positive_corrections.csv','https://partner.steamgames.com/doc/webapi/IUserReviewsService']);

// 6 Intervals
s=add('月度档案提供上下界，需要直接建模区间','不假定月内每天等速增长；包围依赖累计估计单调及日期一致假设','数据：11,452 款目标与 55,355 个原始端点引用');
addtable(s,[['端点','左侧记录','右侧记录'],['第 7 日累计量','C7_left','C7_right'],['第 60 日累计量','C60_left','C60_right']],[380,378,378],{h:205,size:19});
text(s,'Lower bound formula','L = max(0, C60_left − C7_right)',77,465,1110,50,25,C.blue,true);
text(s,'Upper bound formula','U = C60_right − C7_left',77,526,1110,50,25,C.blue,true);
text(s,'Interval warning','零宽区间仍然是第三方估计的条件约束；它不会变成独立实售。',77,598,1110,39,17,C.muted);
noteSource(s,['左侧记录严格早于目标日零点，右侧不早于次日零点，因此包围整个目标日，不声称为最窄的日末边界。','不把区间中点当作精确标签。模型最大化预测值落入观测区间的概率。','整数计数单元使[0,0]和正数点区间也具有概率质量，避免CDF相减为零。'],['targets/scripts/verify_target_provenance.py','targets/target_provenance_qa.json','analysis/interval_model.py']);

// 7 Features and missingness
s=add('新增信息保留分母，缺失与零分开处理','原始表不补零；模型填补、标准化与缺失指示只在训练集合拟合','数据：最终主模型字段状态');
addtable(s,[['特征组','定义','可定义游戏数'],['基准','log(1+购买评论数)／好评率',`${num(q.main_complete_or_no_negative_games)}／${num(q.main_complete_or_no_negative_games-q.main_zero_reviews)}`],['时长','稳定差评的发评分钟数中位数、低于120分钟比例',num(q.main_playtime_defined)],['痛点','非空稳定三语正文中的技术、内容规则命中比例',num(q.main_pain_defined)],['小分母检查','至少3条非空稳定三语差评的敏感性集合',num(q.main_pain_text_at_least3)]],[200,720,216],{h:355,size:17});
text(s,'Missing-state note',`其中 ${num(q.main_zero_reviews)} 款零评论，${num(q.main_zero_negative)} 款零负评；这些状态不会被解释成零分钟。`,75,605,1120,37,17,C.muted);
noteSource(s,['首周零评论意味着好评率未定义。零负评意味着负评时长与痛点比例未定义，不能等同于零。','基准使用当前存活、创建于首周的全语言汇总；时长和正文另要求首周后未编辑及三种研究语言。空白正文不计入痛点分母，有效时长仍可保留。','时长不代表真实退款，120分钟只是事前定义的可解释特征。'],['analysis/outputs/cohort_summary.json','analysis/outputs/all_history_joined_field_status.csv']);

// 8 Measurement quality
s=add('痛点词典能识别一部分问题，仍有漏检','最终冻结验证：60 款不同游戏各 1 条评论；两名独立 AI 审阅者与共识','数据：最终词典验证；这些标签不是人工金标准');
addbars(s,['精确率','召回率','F1'],[{name:'技术痛点',values:[p.tech.dictionary_precision,p.tech.dictionary_recall,p.tech.dictionary_f1],fill:C.blue},{name:'内容痛点',values:[p.content.dictionary_precision,p.content.dictionary_recall,p.content.dictionary_f1],fill:C.warm}],
 'analysis/pain_final_validation_audit.json; frozen v3.0 dictionary versus two-AI adjudicated reference; precision, recall and F1; n=60 distinct games',{h:364,y:222,max:1.13,legend:true});
text(s,'Measurement interpretation','主模型使用可复算的痛点代理；上一版词典另作敏感性，不在最终验证后追调。',76,611,1110,35,17,C.muted);
noteSource(s,[`技术精确率${f(p.tech.dictionary_precision)}、召回率${f(p.tech.dictionary_recall)}；内容精确率${f(p.content.dictionary_precision)}、召回率${f(p.content.dictionary_recall)}。`,'原始审阅标签、分歧与共识都保留。报告同时给出相对两位审阅者各自标签的表现。',`68款词典开发游戏中有${data.annotation_overlap.development_games_in_main_test}款落入主测试。若有交集，另排除全部开发游戏重跑；开发未使用销量目标。`],['analysis/pain_final_validation_audit.json','analysis/pain_final_labels_root.csv','analysis/pain_final_labels_analysis_agent.csv','analysis/outputs/annotation_game_split_summary.json']);

// 9 Temporal split
s=add('训练和调参都隔离晚于预测时点的标签','根据发行日划分，同日游戏同侧；月度右包围记录必须已在下一阶段前出现','数据：主分析 split_manifest.csv 与独立方法审查');
const blocks=[{x:72,title:'内部训练',n:e.inner_train_n,caption:'拟合参数与预处理'},{x:458,title:'验证',n:e.validation_n,caption:'选择预先固定的正则参数'},{x:844,title:'测试',n:e.test_n,caption:'只作最终评价'}];
for(const b of blocks){box(s,b.title+' panel',b.x,248,364,225,C.light);text(s,b.title+' heading',b.title,b.x+22,267,320,41,22,C.ink,true);text(s,b.title+' count',num(b.n),b.x+22,323,320,69,34,C.blue,true);text(s,b.title+' caption',b.caption,b.x+22,413,320,39,16,C.muted);}
text(s,'Final fitting',`最后拟合使用 ${num(e.train_n)} 款；测试切点 ${e.test_cut.slice(0,10)}`,76,514,1130,51,23,C.ink,true);
text(s,'Backtest interpretation','这是按时间划分的回溯模拟；资料事后修订与评论存续偏差仍然存在。',76,591,1130,43,18,C.muted);
noteSource(s,['独立审查发现验证标签也需要时间隔离，已在最终运行前修复。','右包围时间隔离只解决机械未来点使用，不能证明历史资料当时已经公开，也不恢复删除评论。'],['analysis/outputs/main_all_widths_complete/split_manifest.csv','qa/independent_analysis_review.md']);

// 10 Main comparison
s=add('同一测试集合比较七种特征配置',`区间负对数似然越低越好；测试 ${num(e.test_n)} 款；${e.test_launch_min.slice(0,10)} 至 ${e.test_launch_max.slice(0,10)}`,'数据：主模型逐游戏预测与汇总');
const keys=['intercept','approval_only','reviews_only','baseline','plus_playtime','plus_pain','full'];
addbars(s,['仅截距','仅好评率','仅评论数','基准','加时长','加痛点','全特征'],[{name:'区间负对数似然',values:keys.map(k=>m[k].test_interval_nll),fill:C.blue}],
 'analysis/outputs/main_all_widths_complete/model_metrics.csv; test_interval_nll for seven models; identical held-out game set',{h:390,max:Math.max(...keys.map(k=>m[k].test_interval_nll))*1.18});
noteSource(s,[data.main_claim,'这里只能比较相同测试集合的区间NLL。数值改善不等于真实份数误差已经下降。'],['analysis/outputs/main_all_widths_complete/model_metrics.csv','analysis/outputs/main_all_widths_complete/test_game_predictions.csv']);

// 11 Paired uncertainty
s=add('增量比较同时报告不确定性与可辨识范围','全部差值均为扩展模型减基准；负值表示相应指标改善','数据：固定模型；各 2,000 次游戏及发行年月块重抽样');
const names={reviews_only:'仅评论数',plus_playtime:'加时长',plus_pain:'加痛点',full:'全部特征'};
addtable(s,[['模型','NLL差','按游戏95%区间','按月块95%区间','潜在估计目标误差差界'],...Object.keys(names).map(k=>[names[k],f(c[k].interval_nll_difference),ci(c[k].interval_nll_difference_bootstrap95),ci(c[k].month_cluster_bootstrap95),ci([c[k].true_log_mae_difference_identified_lower,c[k].true_log_mae_difference_identified_upper])])],[150,120,245,245,376],{h:295,size:16});
const tr=[c.full.true_log_mae_difference_identified_lower,c.full.true_log_mae_difference_identified_upper];
text(s,'Identification finding',tr[0]<=0&&tr[1]>=0?'潜在估计目标的误差差界跨零，尚不能认定该目标的 MAE 必然改善。':'潜在估计目标的误差差界仍以估计区间与工作假设为条件。',75,557,1120,76,20,C.ink,true);
noteSource(s,[`NLL月块重抽样保留每个抽中月份的全部游戏，共${c.full.test_release_month_blocks}个测试发行月块；它保持游戏加权，不以月份简单平均。`,'重抽样条件于已经拟合的模型，未覆盖重新训练、估计器、日期或语言测量误差。月块调整只针对NLL。','误差差范围让两个模型共享区间内同一个潜在估计目标，不将各自上下界独立相减，也不涵盖估计份数与实际净售的偏差。'],['analysis/outputs/main_all_widths_complete/paired_comparisons.json','analysis/interval_model.py']);

// 12 Prespecified sensitivities
const standard=data.sensitivities.filter(x=>x.status==='completed'&&x.scenario!=='main_all_widths_complete'&&!x.scenario.startsWith('provider_added_'));
for(let at=0;at<standard.length;at+=7){
  const group=standard.slice(at,at+7);
  s=add(standard.length>7?`口径变化检查（${Math.floor(at/7)+1}/${Math.ceil(standard.length/7)}）`:'主结论需要经受口径变化检查','各情景沿用主分析日历切点，比较其自身同集合中的全特征与基准','数据：各事前声明或测量诊断触发情景的配对结果');
  addtable(s,[['情景','游戏数','NLL差','月块95%区间'],...group.map(x=>[x.name,num(x.n_games),f(x.delta),ci(x.month_ci)])],[570,150,150,266],{h:Math.min(397,72+group.length*46),size:16});
  noteSource(s,['不同情景选择的游戏不同，不能把它们的NLL水平横向排名。关注扩展相对基准的方向与不确定性是否变化。','历史时间戳时区包络保持评论窗口不变；发行日期重锚则同时改变评论和目标窗口。测量异常触发的补充检查在最终模型结果前声明。'],['analysis/outputs/all_experiment_summaries.json','analysis/ANALYSIS_PLAN.md']);
}

// 13 Supplemental anchors
const supplemental=data.sensitivities.filter(x=>x.scenario.startsWith('provider_added_')&&x.status==='completed');
s=add('发行日期不确定的游戏仍保留独立情景','同一游戏每个情景只保留一个日期，不把多个窗口算成多个游戏','数据：提供者首次日期补充与窗口审计');
if(supplemental.length){addtable(s,[['日期情景','合计游戏数','测试数','全特征减基准NLL'],...supplemental.map(x=>[x.name,num(x.n_games),num(x.test_n),f(x.delta)])],[560,180,160,236],{h:270,size:17});}
else{text(s,'Supplement status','日期补充已保留逐游戏字段与诊断，未形成满足时间样本条件的独立模型。',77,254,1100,150,23,C.ink);}
text(s,'Anchor interpretation','官方日期主结果保持固定。中心、最早、最晚日期分别执行，不根据测试效果选择日期。',76,553,1120,80,20,C.ink);
noteSource(s,['来源日期的精度范围完整保留，评论与目标使用同一情景日期。','内部日期冲突或无法覆盖全部精度范围的记录只作诊断，不强行纳入主样本。'],['targets/provider_anchor_supplement/README_ZH.md','analysis/outputs/all_experiment_summaries.json']);

// 14 Actual income
const im=data.actual_main;
s=add('实际收入提供独立但很小的一组检验',`${im.baseline.matched_complete_games} 款合格游戏，${im.baseline.test_games} 次滚动预测；纵轴为 log(1+美元毛收入) 的平均绝对误差`,'来源：PlayWay 原始财报与统一刷新评论快照');
addbars(s,['基准','加时长','加痛点','全特征'],[{name:'对数平均绝对误差',values:['baseline','plus_playtime','plus_pain','full'].map(k=>im[k].log_mae),fill:C.blue}],
 `analysis/actual_income_current_snapshot/summary.json; scenario ${data.actual_main_scenario}; log_mae, four fixed-alpha models; target actual reported Steam gross revenue days31-60 in USD`,{h:354,max:Math.max(...['baseline','plus_playtime','plus_pain','full'].map(k=>im[k].log_mae))*1.2});
text(s,'Income interpretation','目标是第 31—60 日毛收入；样本小、披露选择强，不能外推为全市场实售增益。',74,607,1120,40,17,C.muted);
noteSource(s,[data.income_claim,'原始9款冻结快照中，加时长5次都没有改善，刷新快照另外保留，不能覆盖旧结果。','911 Operator存在更早付费测试、DLC范围未知及779千与982千美元的跨报告冲突，只进入单列争议敏感性。'],['analysis/actual_income_current_snapshot/summary.json','actual_sources/independent_revenue_verification.json','qa/911_operator_income_verification.json']);

// External net sales: three cases, never a pooled success-rate claim.
s=add('三款独立净售案例逐款检验外部迁移','每款仅使用其预测时点以前的历史训练标签；固定正则参数，不汇总三款平均增益','来源：开发者净售图表、锁定读图区间与本轮统一评论快照');
const extRows=data.external_net.cases.map(k=>{
  const b=data.external_predictions.find(x=>x.app_id===k.app_id&&x.model==='baseline');
  const a=data.external_predictions.find(x=>x.app_id===k.app_id&&x.model==='full');
  const z=data.external_comparisons.find(x=>x.app_id===k.app_id&&x.model==='full');
  return [k.name,k.target_lower===k.target_upper?num(k.target_lower):`${num(k.target_lower)}—${num(k.target_upper)}`,f(b.prediction_units,1),f(a.prediction_units,1),ci([z.log_abs_error_difference_lower,z.log_abs_error_difference_upper])];
});
addtable(s,[['游戏','来源净售份数','基准预测','全特征预测','对数误差差范围'],...extRows],[300,235,160,170,271],{h:320,size:17});
text(s,'External interpretation','训练的是第三方估计增量，评价的是独立净售；来源时区和图像精度仍有限制。',75,586,1120,61,18,C.muted);
noteSource(s,['三款都不在15,161款历史档案帧中，并从每份训练名单显式排除。','The Merchant’s Eden 的561份是原图整数重构；Loan Shark和Alchemistry保留原项目锁定读图区间。本轮没有把后两者冒称重新数字化。','Loan Shark体量较短，不把低于120分钟直接解释为弃玩。所有四种模型的逐款结果在完整报告，不根据这三案重新选模型。'],['qa/external_net_sales_cases.csv','analysis/external_net_sales/case_predictions.csv','analysis/external_net_sales/paired_case_error_bounds.csv']);

// 15 Scope and limitations
s=add('预测表现需要结合数据生成过程解释','当前结果用于提出和检验预测证据，尚不能识别评论对销量的因果作用','来源：估计器说明、采集审计与独立方法审查');
addtable(s,[['限制','对结论的影响'],['估计目标并非独立实售','销量估计器本身可能使用评论与游玩信号'],['回溯快照与公开档案','删评、改评、事后修订和档案选择不能完全消除'],['弱标注与小分母','漏识别和少量负评可能降低特征可靠性'],['独立实际收入样本很小','不能以少数滚动预测证明普遍有效或普遍无效']],[350,786],{h:353,size:18});
noteSource(s,['这些限制影响可以作出的结论范围，而不是把已经完成的数据和实验抹掉。','完整报告同时提供缺失结构和不同情景，帮助判断问题在哪里。'],['https://gamalytic.com/about','qa/independent_analysis_review.md','analysis/pain_final_validation_audit.json']);

// 16 Reproducibility
s=add('数据、逐款预测与代码共同构成可复算交付','每一层都有来源、窗口、排除原因和哈希；原 38 款试点独立保留','文件：完整研究报告、答辩材料与复算包');
addtable(s,[['复核任务','对应材料'],['检查样本与字段','完整注册表、历史帧、窗口和缺失状态'],['复算模型与比较','冻结输入、训练参数、逐游戏预测、汇总脚本'],['追溯原始证据','评论响应、月度来源行、发行商PDF与校验值'],['继续原精确日度目标','完整授权历史接入程序与明确的访问缺口']],[350,786],{h:345,size:18});
text(s,'Reproducibility note','本轮保留真实版本记录与 AI 辅助说明；不虚构团队成员贡献或人工验证。',77,610,1110,37,17,C.muted);
noteSource(s,['轻量包支持离线重跑研究，完整证据包支持重新核查来源。','核心代码在当前环境运行过；实际在线重新采集还取决于来源接口和合法访问权限。'],['RUN_ALL.md','deliverables/report_source_manifest.json','registry/README.md']);

// 17 Closing
s=add('研究已从候选整理推进到完整实验','公开数据研究已完成；独立精确日度实售的缺口仍按原口径记录','结论：本报告全部数据与可复算结果');
text(s,'Closing scope',`${num(q.main_complete_or_no_negative_games)} 款`,77,239,1090,83,42,C.blue,true);
text(s,'Closing descriptor','完成同窗口区间建模与时间外评估',78,333,1090,50,24,C.ink);
text(s,'Closing research claim',`全特征相对基准区间 NLL 差 ${f(delta)}\n实际收入检验采用 ${im.baseline.test_games} 次滚动预测`,78,420,1090,100,23,C.ink);
text(s,'Closing boundary','仍需扩充同窗口日度估计与独立净售标签；5,000 是阶段规模目标，采集不设此上限。',79,570,1110,70,19,C.muted);
noteSource(s,['结尾回到研究问题：信息是否有用需要由公平的样本外比较回答，不能只凭好评率直觉或个别评论。','不把条件区间的完成等同于独立实际售出份数的完成。'],['deliverables/steam_research_full_report_20261209.md','deliverables/verified_research_summary.json']);

const finalPath=path.join(root,'deliverables/steam_research_defense_20261209.pptx');
const result=await saveDeck(d,{workspaceDir:root,finalPath,stem:'final-deck',tableSlides,chartSlides,chartSources});
const validation=path.join(root,'qa/presentation_validation.json');await fs.copyFile(result.receiptPath,validation);
await fs.copyFile(path.join(result.staging,'render_provenance.json'),path.join(root,'qa/presentation_render_provenance.json'));
await fs.writeFile(path.join(root,'deliverables/presentation_receipt.json'),JSON.stringify({slides:d.p.slides.items.length,charts:chartSlides,tables:tableSlides,finalPath,sha256:result.finalSha256,bytes:result.byteCount,validation,allSlidesRenderedFromFinalPptx:true,nativePowerPointOpened:false},null,2));
console.log(JSON.stringify({slides:d.p.slides.items.length,finalPath,sha256:result.finalSha256,staging:result.staging}));
