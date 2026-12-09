# 全候选研究状态

保留原始 142,633 行与原字段，在 `fullrun_` 前缀列追加本轮最终状态。原字段是先前快照，不回写成新事实。

`included_in_completed_interval_auxiliary_research` 表示已在本轮区间辅助模型中处理；`fullrun_main_split` 区分训练、验证、测试或时间隔离。它不是独立实售样本资格。

`outside_examined_monthly_estimate_frame` 仅表示没有进入本项目取得的月度估计档案帧，不表示该游戏没有实际销量，也不否认另有财报或净售案例目标。独立净售与实际收入是否已得、是否已检验，由相应的 `fullrun_independent_net_case_` 和 `fullrun_actual_income_` 字段单独表达。其他成熟候选继续保留完整取数队列，不以 5,000 截断。

`fullrun_in_historical_frame` 对应 15,161 个历史档案编号。与官方日期不同的 provider 情景和实际财报收入补充单独存储，避免把同一游戏多窗口计为多款。
