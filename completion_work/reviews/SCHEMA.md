# 评论输入的范围、字段与缺失值

本目录只交付评论输入、公开原始回执、完整性状态和发评时长特征。实际销量、估计销量区间、人工或词典痛点标签和模型结果位于目标与分析模块。评论量不能作为真实销量替代标签。

## 分析主键

主目录每个 `app_id` 只有一个固定官方日期窗口。每条 counts、negative features 与评论行同时保存 `window_start`、`window_end` 和 `window_protocol_id`。不同目录合并时必须核对这三个窗口字段；禁止只按游戏编号把不同日期的评论混接。

| 目录 | 观察单位 | 窗口依据 | 使用边界 |
| --- | --- | --- | --- |
| 主目录 | 一款游戏的固定官方日期窗口 | 原官方日期队列，加 29 款仍在 EA 的挂起误报修复 | 官方日期敏感性，不等于逐款核实的首次付费瞬间 |
| `actual_supplement` | 一款游戏一个窗口 | 15 款已披露收入案例，加 911 Operator 争议敏感性 | 9 个完全同窗输入复用主帧，其余单独采；不改主帧总数 |
| `external_net_supplement` | 一款独立净售案例一个窗口 | 三个锁定的官方日期日历窗口 | 只用于外部逐案预测，不进入训练，也不凭三案例推断平均效果 |
| `provider_supplement` | 一款游戏的一种可能日期 | provider 首次日期及原始印刷精度 | 必须使用 `window_id`；58 款的 88 个窗口不能算作 88 款独立游戏 |
| `verified_early_paid_supplement` | 一款游戏一个新核实早期付费窗口 | 目标审计模块的一手日期证据 | 独立重锚敏感性；原官方窗口仍完整保留 |

所有窗口均为 UTC 日历首日至第 7 日，起止秒都包含，长度为 604800 秒。用午夜表达一个日期属于日历代理，不能声称获知真实发售瞬间。

## `firstweek_counts.csv`

| 字段 | 含义与接受条件 |
| --- | --- |
| `window_query_success` | API 明确给出非负整数的总数、正评数与负评数，正负加总相等；可见样本时间符合窗口 |
| `window_total_reviews` / `window_total_positive` / `window_total_negative` | 当前仍可见、按 Steam 购买与全部语言筛选的首周索引汇总。失败为缺失，不填零 |
| `approval_rate` | 正评数除以总数。明确零总数时仍为缺失，因为分母是零 |
| `fetched_at_utc` / `response_receipt` / `full_response_sha256` | 获取时刻、相对项目根目录的完整回执路径、原响应 SHA-256 |
| `retrospective_surviving_reviews` | 回溯获取当前仍可见评论，不能解释为历史第 7 天冻结快照 |
| `first_paid_instant_verified` / `training_ready` | 本采集模块不把官方日期自动提升为首次付费瞬间，两者保持 false |
| `canonical_launch_predates_reviews_beta` | 主目录标记官方锚是否早于 Steam Reviews 公开测试。此时回溯零不能证明当年没有客户反馈 |

请求使用 Steam 官方评论服务、`filter=1`、`purchase_type=0`、全部语言、启用 off-topic 活动过滤与每页 100 条上限。详情见原始 query，不依赖字段中文释义推断筛选条件。

## `negative_game_features.csv`

| 字段 | 含义 |
| --- | --- |
| `negative_index_count_from_summary` | 首页汇总的负评数 |
| `negative_index_count_during_fetch` | 负评分页期间明确且稳定的匹配索引。没有负评时不适用 |
| `negative_reviews_retrieved_unique` | 返回的去重记录数。负评接口可能返回当前已变为正评的记录，保留原始矛盾，不伪造为负评 |
| `negative_reviews_valid_window_purchase_sentiment` | 同时满足本窗口、Steam 购买及当前明确负评的记录数 |
| `negative_retrieval_complete` | true：索引与有效记录精确吻合、没有标识或重复载荷矛盾；false：部分返回或矛盾；缺失：明确没有负评，不适用 |
| `trilingual_negative_reviews_not_modified_after_week1` | 英语、简中或繁中，`created <= updated <= window_end` 的合格负评记录数。此字段包括正文为空的记录 |
| `eligible_nonempty_pain_texts` | 上述合格记录中正文为非空字符串的数量，才是痛点编码分母 |
| `eligible_pain_text_missing_or_blank` | 合格记录中正文缺失、空串或纯空白的数量。不能编码成“没有痛点” |
| `eligible_negative_reviews_with_playtime` | 合格记录中明确存在非负整数 `playtime_at_review` 的数量。空正文仍可有有效时长 |
| `eligible_negative_reviews_missing_playtime` | 合格记录中缺少发评时长的数量 |
| `negative_playtime_at_review_median_minutes` | 有效发评时长的中位数，单位分钟。无有效分母则缺失 |
| `negative_under_2h_fraction` | 有效发评时长中严格小于 120 分钟的比例。它不是弃玩率，也不是退款率 |
| `eligible_playtime_records_above_7_calendar_days` | 合格发评时长严格大于 10080 分钟的数量，仅用于早期访问或计时诊断，不截断或自动排除 |

完整分页、非空正文和时长可用是三个不同条件。研究必须分别报告条件过滤后的游戏数，不能把所有没有时长特征的游戏说成数据抓取失败。

## `negative_reviews_all_languages.jsonl`

每行一条返回记录，保留公开正文、评论编号、语言、创建时间、修改时间、明确情感与购买标记、发评时长及其窗口和回执。扁平分析表不复制作者 Steam 账号；完整公开原响应保留在 raw 回执中。

`eligible_trilingual_unmodified` 是语言、时间、负评、购买和载荷一致性资格；`eligible_nonempty_pain_text` 另要求正文非空；`eligible_trilingual_unmodified_with_playtime` 另要求发评时长明确可用。两种资格分别计算，不能用一个分母代替另一个。

`timestamp_updated <= window_end` 只能排除可见的后改正文，不恢复已经删除的评论，也不能证明研究者在历史第 7 天已能观察到今日全部资料。

## 完成标志与复核

主目录仅在 `primary_frame_ready.json` 出现后才代表最后差异补查、最终导出和独立复算均成功。补充目录的 `final_export_ready.json` 表示所有窗口与有限补查已完成、正式 JSONL 已落盘；各目录 `independent_recompute_qa.json` 另记独立复算结果。

运行中的 `completion.json` 可先标记查询队列结束，随后还会进行有限差异补查与重导出。不能仅凭此文件存在，就使用运行中的 JSONL 作为最终语料。

所有缺失 ID、当前情感冲突和 API 异常均留原始证据。存在无法返回的索引记录时保留部分状态，不用空行、零值、评论数推算或删除异常来补齐。
