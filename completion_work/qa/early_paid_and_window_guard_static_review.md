# 更早付费阶段替换与窗口防混静态复核

结论：未发现实质性阻断错误。此检查只读代码和固定来源/队列，没有读取最终第三批痛点评审标签或模型结果。

替换脚本先取33状态表中 generic verified_reanchor_required 的 app 集合，从官方主面板去除这些app，再加入新目标、连续访问与首周评论各层均完整的新窗；对只有有限beta、早日缺历史、日期矛盾而无新窗者，没有把旧窗留下。新目标必须属于移除名单；target同app及window_id重复、拼接后app重复都会报错。

counts、负评汇总和逐条JSONL通过 app_id + window_id + 协议 + 整秒起止时间核对；target预期协议重命名后与实采协议分列，避免merge后同名覆盖。forecast固定end+1秒。来源日期、有限测试和first_paid_launch_verified=False字段保留。

沿用主实验冻结的test/validation日历切点并调用已审fit_experiment：inner training标签右包围点早于first validation forecast；validation和final train标签右包围点都早于first test forecast。中位数等预处理分别只在对应训练集拟合，补窗没有以分数选日期。独立provider三情景不与本替换情景叠加。

外部三案新增的所有输入窗口防混建议也已解决。当前实现要求最终采集QA导出ready文件，避免在导出中的目录上抢跑。最终样本、purge及指标仍需结果出齐后的独立数值核对。
