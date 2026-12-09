# 全量首周评论与负评采集

本目录先覆盖全部 14,929 个有官方日期锚点的历史档案游戏。范围来自上一轮固定的 15,161 个编号历史框，原 232 个编号的挂起原因在旧全目录保留。元数据复核修复了 29 个仍处 EA、计划退出时间却被误当实际退出的条目，另存补充队列；完整官方日期查询框因此是 14,958。旧队列和计划不改。本轮不以 200、5,000 或负评条数为终止阈值。

## 采集窗口与来源

Steam 官方 `IUserReviewsService/GetAppReviews/v1/`：`filter=1`、`review_type=0` 首页汇总，负评分页 `review_type=2`；`purchase_type=0` 仅 Steam 购买；全部语言；`filter_offtopic_activity=true`；每页最多 100。

UTC 首发日算第 1 天，窗口为 `[floor(launch_ts/86400)*86400, +604799]`，两端包含。只有在 `query_summary` 明确返回非负整数总数、正数、负数，加总相符且返回评论时间戳与窗口相符时，才接受汇总。明确零与字段缺失分别保存。这里获取的是当前仍可见的回溯评论；后来的删除和修改会影响可见性。

全局初始限速 4 请求/秒，最多 16 并发。遇 HTTP 429 尊重 Retry-After 并自动降低全局请求频率；5xx 和网络失败保留每次尝试并退避。固定队列中不存在年龄不足 60 天的游戏，最年轻游戏也已 168 天。全部队列的官方类型均为游戏 type 0。

官方日期不等于已逐款证明的首次付费时刻。已知 EA 起点问题由目标目录处理；如果另有新锚，应另建窗口而不能混接此目录的汇总。

## 缓存与正文规则

最初 200 款汇总与 113 款负评资料复用上一轮冻结凭据。旧文件未改动。新首请求同时取回 100 条全语言评论：若这一页覆盖完整汇总且负评数量相符，直接验收负评；否则走完整负评游标分页。正文全部保留，分析用英、简中、繁中，且 `created <= updated <= 首周结束`。发评时长只用明确存在的非负 `playtime_at_review`，单位分钟。

每款的时长中位数和不足 120 分钟比例按实际有时长的合格负评计算。没有负评、没有合格语言/未后改正文、时长字段缺失、分页不完整分别标记，不把这些情形填为 0。原来两款索引与正文不一致的冻结异常保持可追溯。

稳定三语负评与可供痛点分类的非空正文分开计数。空串和纯空白正文保留其时长，但不进入痛点分母，不编码为“没有痛点”。发评时长超过整整 7 天（10,080 分钟）另作日期/早期访问诊断，数值不截断，也不据此自动排除游戏。它可能提示遗漏 EA 起点、提前访问或时长统计问题，须由外部日期证据判断。

## 文件

- `collection_plan.json`、`fixed_queue.csv`：固定来源、顺序、哈希与窗口。
- `ea_correction_supplement_queue.csv`、其来源快照与计划：29 款 EA 挂起误报修复，不改发售日期。
- `final_queue.csv`：原队列与 EA 补充队列的去重并集，补充采集结束后生成。
- `raw/`：完整公开 JSON 响应和请求、状态、哈希、重试回执。
- `game_state/{appid}.json`：逐款 counts、summary、pages、reviews；可断点续跑。
- `firstweek_counts.csv`：首周总数/正负/好评率与验收状态。
- `negative_game_features.csv`：负评分页状态、语言/编辑筛选数、时长特征。
- `negative_reviews_all_languages.jsonl`：所有返回负评记录。正式完成后重建；运行中可能只是预检阶段文件。主帧必须等 `primary_frame_ready.json`，补充帧必须等各自 `final_export_ready.json`，不能只凭 `queue_finished` 开始正式分析。
- `progress.json`：每 250 款的进度及网络请求状态。
- `completion.json`：当前进程结束的快照，只有 `queue_finished=true` 说明全队列结束。
- `audit_full_reviews.py`：不调用采集器、不请求网络的独立计算核验。
- `primary_frame_ready.json`：主帧的最终导出、原始响应覆盖核验及独立特征复算均通过后才发布。
- `gap_raw_coverage_qa.json`、`gap_raw_coverage_qa_by_partition.csv`：从原始汇总及逐页响应独立重算的负评覆盖证据；与完整正评正文覆盖分开。
- `gap_verification_execution_result.json`：固定 44 款有限复核的实际页数、优化前后保存回执数、缓存覆盖数与明确的理论页数下界；后者不是测得的反事实请求总数。
- `remaining_negative_discrepancies.csv/json`：所有仍有索引/正文差异的游戏、明确原因、分页数量与有限补查结果。
- `final_data_summary.json`、`coverage_by_launch_year.csv`、`mutually_exclusive_game_status.csv`：全量结束后的最终验收与互斥状态计数。
- `actual_supplement/`：15 款实际收入与 911 争议敏感性案例，复用 9 个主窗口，另取 7 个窗口，不改变历史主帧。
- `external_net_supplement/`：原 1 个净售点值与 2 个净售区间案例的当前评论输入，只供冻结模型逐例预测，不进入训练。
- `provider_supplement/`：58 款游戏的 88 个 provider 日期假设窗口，逐层用 window_id 与 appid/起止秒区分，不把多窗口当多个独立游戏。
- `verified_early_paid_supplement/`：有一手日期证据、可匹配历史目标的新早期付费窗口，作为独立重锚敏感性，不改主队列。
- `SCHEMA.md`：主键、窗口、正文和时长资格、零值与缺失的具体定义。
- `collection_delivery_manifest.json`、`all_review_collection_finished.json`：五个数据帧全部采集与独立核验结束后的统一清单、哈希和最终完成状态。

`strict_original_training_ready` 始终为 false；仅采齐评论，不代表获得了原题的独立实售或精确 day7/day60 销量。条件区间模型另接目标模块，痛点编码另接分析模块。

## 运行

从项目根目录运行。公开接口采集只用 Python 标准库；最终 Parquet 导出使用 `export_requirements.txt` 中固定版本的 pandas 与 pyarrow。先启动一次主采集；主采集完成后，唯一后处理编排器按顺序执行修复、固定缺口复核、原始响应 QA、导出、独立特征 QA 与四个补充数据帧。

```bash
python completion_work/reviews/collect_full_reviews.py --execute --rate 4 --workers 16
python completion_work/reviews/run_postprocessing_when_ready.py
```

主采集器和各补充采集器默认只输出计划，只有 `--execute` 会发网络请求；后处理编排器本身会执行已经固定的采集步骤。已有逐款状态与成功请求缓存继续复用。`--limit` 仅供已执行的 20 款预检，不是正式全量运行的限制；完整执行不传该参数。补充采集与差异复核在主队列结束后运行，共用同样的 4 请求/秒上限，不能同时另开主采集器。差异复核只为实际缺少 ID 的游戏尝试全部情感分页；当前正评误出现在负评接口的情形已有直接证据，无需额外重采。失败或部分返回保留原始证据，修复另留前后版本，不能删除异常再宣称全量无误。

若环境或进程中断，先核对原任务是否仍活跃，不能同时起第二份采集。编排器支持 `--resume-from STEP`，但只允许跳过 `postprocessing_progress.json` 已记录成功的前序步骤；原始响应与旧阶段输出均保留。`primary_execution.lock` 与 `postprocessing_execution.lock` 另防同一阶段重复启动。具体已发生的重连恢复与限界复核执行优化记录在 `run_history/`。

只重新导出与离线核验主帧时，可依次运行 `audit_gap_raw_coverage.py`、`finalize_review_exports.py`、`audit_full_reviews.py`；它们不请求网络。补充帧的 `--export-only` 只重建导出，再用 `audit_gap_raw_coverage.py --directories ...` 与 `audit_supplements.py --directories ...` 核验。不要手工伪造 ready 标志。

原 200 款复用的原始响应仍引用项目根下 `fullscale_work/launch/`；迁移或复跑包必须同时保留这些已引用文件，不能只复制本目录。首发早于 2013-11-25 Steam Reviews 公开测试日期的游戏另列标记，回溯零不能证明当时没有任何用户反馈。

## 一手文档

- https://partner.steamgames.com/doc/webapi/IUserReviewsService
- https://store.steampowered.com/oldnews/11953

