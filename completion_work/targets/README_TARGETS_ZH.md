# 历史销量目标：已完成的转换、修正与访问边界

本目录把已取得的 15,161 款历史档案全部转成了一款一行的可核查目标表，供本轮实际实验连接。没有把月度区间中点当作精确销量，也没有把第三方估计改称真实净销量。旧冻结数据和原 38 款试点保持原样。

## 本轮可交付的目标

| 输出 | 覆盖与用途 |
| --- | --- |
| `all_history_game_targets.csv` / `.parquet` | 15,161 个 appid 全保留，逐款列出目标、缺失和处置原因 |
| `official_utc_interval_candidates.csv` | 11,452 款有历史有价记录、官方游戏类型、可包围端点且没有已知未解决初始窗口问题的条件区间候选 |
| `target_summary.json` | 各步骤数量和输入哈希 |
| `target_provenance_qa.json` | 55,355 个端点引用直接追到 49,440 个不同原始 CSV 行，全部相符 |
| `ea_false_positive_corrections.csv` | 29 款 EA 误标修正及 Steam 原始响应哈希 |
| `interval_target_characteristics.json` | 年份与区间宽度分布 |

这些游戏按官方时间锚的发售日为第 1 天，评论窗口为 UTC 当日零时到第 7 日末；目标为第 60 日末累计估计减第 7 日末累计估计。主情景明确假设历史档案中的无时区字符串按 UTC 理解；首发包含早期付费 EA 的要求并未删除，仍未证实的起点保留诊断。

11,452 款候选覆盖 2015-01-02 至 2024-08-02，其中 10,793 款的两个端点各有不超过 35 日的包围跨度。35 日只提供敏感性子集，不截断全体。目标区间中位宽度为 403 份估计销量；5,200 款下界为零。1,275 款区间宽度为零，其中 995 款为 `[0,0]`、280 款为正值单点：这是单调累计估计假设下的点识别，并非新增日 7／日 60 观测，更不是独立实售点值。

目标值仅从实际保留的月度观察取界，使用 `[max(0, L60-U7), U60-L7]`。上下界成立依赖累计估计在观察之间不下降；没有凭空给未知的发售前累计值填零。观测来源带有 Action 类别选择，不能据此代表全部 Steam 游戏。

## 时钟和日期敏感性

`tz_envelope_lower/upper` 允许历史来源时钟在每个观察时点取 UTC−12 至 UTC+14 小时的民用时区偏移，再保守包围整个目标日；11,450 款候选可得到该版本，532 款的区间比 UTC 主情景更宽，2 款缺少更外侧观察。该范围是显式情景假设，不是对原始时钟的识别。

原 provider 首次发行字段的打印精度情景保存在 `provider_precision_*` 列。它的日期可能不同，不能仅按 appid 就把这套目标与官方日期的首周评论混合。11,452 款中有 8,127 款官方日与 provider 首次发行日相同、3,325 款不同。日期不一致作为诊断与敏感性保留，未作为累计数据的硬性删除条件。

`source_historical_price_usd` 是历史档案提取时的价格，不是已经核实的首周价格。它用于付费候选判定与描述，不应自动成为严格首周可得的模型变量。

## 已修复的 EA 误筛

旧 `restore_history_steam_anchors.py` 只要发现 `release_from_early_access_date` 就认为是已经离开 EA 的游戏，并用“当前锚点是否早于 `steam_release_date`”判定是否已有初始日期。因此仍处于 EA、已经有初始 `steam_release_date`，但另外填写了未来／计划退出日期的游戏会被误隔离。

本轮直接核对原始 Steam JSON，29 款同时满足：当前 `is_early_access=true`；初始官方 `steam_release_date` 早于退出字段；旧档案没有把该初始日期标成 `ea_exit`。这 29 款修正的只是错误的待核标记，原时间锚保持不变，其中 24 款重新进入现有历史区间分析集合。比如 Ravenfield 的初始官方日期是 2017-05-18，退出字段是 2027-01-01，不能把后者的存在当作前者缺失。

完整表保留 `old_official_ea_anchor_hold_flag`、修正后的 `official_known_ea_exit_without_earlier_anchor`、`planned_ea_exit_false_positive_corrected` 与 `official_anchor_raw_receipt`。旧冻结官方表没有改写。其他“EA／更早已可购买”的待核记录仍保留，未把跨平台 `original_release_date` 盲目当作 Steam 起点。

## 原日度档案已完整恢复并清点

从 kilgor 的固定提交 `7c2c7ff077bcaf4554b5b44f1673b1f939c45159` 重新取得 1,460,994 字节 ZIP。

- 原始 `copies sold.csv` 共 66 份，去重 61 款，规范化 14,309 个日历日期观察。
- 46 款有对应的第 7／60 日历日源值；其中 8 款免费，其余 38 款正是原试点。
- 原 38 款的 C7、C60 源值已逐一复算，所有重复文件版本都匹配，没有偷偷替换原结果。
- 其余 15 款在源截止 2024-09-14 时缺少所需日 60 数据。标题清单写了 150 款，不等于公开仓库有 150 条完整日度序列。

审计文件是 `kilgor_all61_daily_target_audit.csv`、`kilgor_daily_observations.csv` 和 `kilgor_recovery_summary.json`。该来源日历日期的时区和具体日末时刻未在本轮独立证实，因此复现的是原试点的源日期值，不升级成精确 UTC 日末真实销售。

## 日度扩张的真实访问条件

2026-12-09 正常请求公开文档列明的 `/game/1001270` 历史字段，在未发送任何凭据的情况下实际返回 HTTP 403，说明需要 API key；响应及哈希保存在 `raw/gamalytic_access_probe_receipt.json`。已停止受限端点，没有伪造凭据或绕开访问限制。当前环境没有配置 `GAMALYTIC_API_KEY`。

官方文档规定单游戏详情需要 API key，并有每分钟请求上限；官方定价页区分过去一年历史与 2015 年以来历史的权限。取得合适权限或用户合法导出的历史文件，是补原日度端点的一条具体路径。是否付费、账号是否已有权限、是否允许数据再分发不能由本目录假定。

`scripts/collect_authorized_gamalytic_history.py` 已准备好完整 112,945 款成熟付费候选队列，优先已有 11,452 条区间的游戏，无 5,000 上限。默认仅 dry-run，已验证队列数及哈希，没有执行批量历史请求。它只在用户提供的合法凭据可用并显式执行时请求；凭据只进目标服务的认证请求头，不写日志；401/403 立即停，429 退避，原始响应可续传。已有脚本不代表已取得相应数据。

截至这个目标子任务完成，新增直接观察的原日 7／日 60 成对估计为 0，独立实际净售为 0。可以完成并运行的是有明确假设的区间辅助实验；不能用候选数或区间条件识别数勾选 5,000 款原精确标签实验。

## 复算

从项目根目录执行：

```bash
python completion_work/targets/scripts/build_interval_targets.py
python completion_work/targets/scripts/verify_target_provenance.py
python completion_work/targets/scripts/audit_kilgor_daily_source.py
python completion_work/targets/scripts/collect_authorized_gamalytic_history.py
```

前三条只读保存的原始文件，最后一条默认不发网络请求。区间构建使用项目中原有 PyArrow 依赖。所有目标表和缺失状态均重新生成；不会改写 `fullscale_work` 的冻结材料。

## 主要来源

- [Gamalytic 官方 API 文档](https://api.gamalytic.com/reference/)及该页公开 Swagger 配置：`raw/gamalytic_api_swagger.js` / `gamalytic_openapi.json`。
- [Gamalytic 官方定价与历史权限](https://gamalytic.com/pricing)。
- [kilgor 固定日度档案](https://github.com/kilgor/Steam-game-data-collection-and-processing-pt1/tree/7c2c7ff077bcaf4554b5b44f1673b1f939c45159)。
- [NicoKuo 固定月度档案](https://github.com/NicoKuo71023/Game-Data-Market-Analysis-Prediction-and-Recommendation-System/tree/f99954a6f1db267d99bbbc4dfb6178c8b3b57d8a)。
- Steam 官方元数据原始响应：`fullscale_work/launch/history_frame_official_anchors/raw/`，本目录逐款保留相对路径与核查哈希。
