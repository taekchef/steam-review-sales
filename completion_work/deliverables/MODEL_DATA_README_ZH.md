# 主分析游戏级数据

`game_level_model_data_20261209.csv` 与最终官方元数据日期主集合一一对应，保存首周计数、稳定差评时长、非空文本痛点比例、条件目标上下界与时间切分。它不是全源候选目录；完整142,633编号注册表另在registry目录。

目标是第三方累计估计约束的第8—60日增量区间，不是独立实际净销量。不要把上下界中点当作已观测销量。原始缺失留空，零评论与零负评指示另存。`split`给出内部训练、验证、测试或时间隔离身份，`used_in_final_training`明确哪些行进入最终拟合；测试行不能用于调参。

完整来源行、全部诊断与复算输入在分析表和证据包；本CSV为便于阅读的精简列视图，没有改变样本或数值。

## 字段字典

| 字段 | 定义、单位与缺失规则 |
| --- | --- |
| app_id | Steam 应用编号；本表限主分析已核官方游戏类型的记录。 |
| name | 来源记录中的游戏名称；连接使用编号，不以名称判断同一游戏。 |
| launch_date | 主辅助情景采用的官方元数据日期，按 UTC 日历处理；尚未逐款证实首次公开付费。 |
| forecast_time | 所选发售日期之后第 8 日 UTC 00:00，即首周结束后的预测时点。 |
| review_window_total_reviews | 当前接口中创建于首周的全语言 Steam 购买评论总索引；包括之后编辑但仍存续的评论。 |
| review_window_total_positive | 上述窗口的正评索引数。 |
| review_window_total_negative | 上述窗口的负评索引数。 |
| eligible_negative_reviews_with_playtime | 创建和最后编辑均在首周、语言合格且有有效发评分钟数的负评条数。 |
| negative_playtime_at_review_median_minutes | 合格负评发表时的游玩分钟数中位数；没有合格记录时留空。 |
| negative_under_2h_fraction | 合格时长负评中发评分钟数小于 120 的比例，取值 0—1；没有分母时留空。 |
| pain_text_n | 创建和最后编辑均在首周的英/简中/繁中负评中，正文非空的条数。 |
| pain_tech_n | 上述非空正文中命中冻结技术痛点规则的条数。 |
| pain_content_n | 上述非空正文中命中冻结内容痛点规则的条数；同一条可同时命中两类。 |
| pain_tech_share | pain_tech_n 除以 pain_text_n；零分母时留空。 |
| pain_content_share | pain_content_n 除以 pain_text_n；零分母时留空。 |
| log_reviews | 评论总索引数取自然对数 log(1+n)。 |
| approval | 正评索引除以评论总索引；零评论时留空。 |
| zero_reviews | 首周总评论索引明确为零的指示变量。 |
| zero_negative | 首周负评索引明确为零的指示变量。 |
| log_median_minutes | 发评分钟数中位数取自然对数 log(1+分钟)；原值缺失时仍缺失。 |
| short_share | 模型使用的不足两小时比例，与 negative_under_2h_fraction 数值相同。 |
| target_lower | 条件第三方估计销量增量的下界，单位为估计份数；不是实售下界。 |
| target_upper | 同一条件区间的上界，单位为估计份数。 |
| target_width | target_upper 减 target_lower；零宽也不表示获得独立实售。 |
| label_bracket_available_time | 两个目标日的右包围观察中较晚的时间，用于训练/验证的时间隔离。 |
| negative_complete_or_not_applicable | 当前协议下负评覆盖及索引核对通过，或该窗口明确没有负评；不保证原子快照。 |
| first_paid_launch_verified | 首次公开付费日期是否已得到证实；False 表示未获证实，不断言从未付费。 |
| source_actually_available_then | 是否证明这些来源在当时预测时点已经公开可用；当前回溯研究保留未证实状态。 |
| original_exact_sales_experiment_ready | 是否符合原题的精确日度端点条件；条件区间不能把此标记升级为 True。 |
| split | 内部训练、验证、测试或标签时点隔离身份。 |
| used_in_final_training | 是否实际进入选参后的最终拟合；部分验证行可进入最终训练，测试行不进入。 |
| target_metric | 明确标识本表目标为第 8—60 日条件第三方估计增量。 |
| independent_actual_unit_sales | 本表目标是否为独立实际售出份数；此处为 False。 |
