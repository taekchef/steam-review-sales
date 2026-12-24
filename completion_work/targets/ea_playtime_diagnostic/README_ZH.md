# 首周异常时长的早期访问处置与独立重锚情景

## 已完成的范围

对最初诊断出的 31 款游戏，以及随后出现的 Secret World Legends、Battlefield 2042，共 **33 款**逐款保留了有界的一手来源处置。它们来自采集中可用的发评当时时长超过一周总分钟数（10,080）的诊断；这个阈值本身不证明发行日期错误，也不是主实验自动删除条件。

主目标表没有修改，SHA256 仍为 `534ad55b0773ef89507a560b96c16c60f0be4ce9c1ffa0f5f959f811a89b7f29`。新增情景为 `verified_early_paid_anchor_replacement`，中文应称“更早持续公开付费可玩日期情景”。它核对比旧元数据更早的付费接触与可比较的持续阶段，**没有声称逐款查明全球最早首次付费时刻**。

|处置|游戏数|含义|
|---|---:|---|
|有一手证据需要在本情景移除旧晚锚|27|涵盖公开 EA、付费高级版提前游玩、旧版本再发行、付费有限测试|
|上述游戏原本在官方日期目标候选中|26|另一款 Secret World Legends 原已不满足历史正价格候选条件|
|有可比较新持续窗口和有效区间目标|13|每 app 一个新窗口，全部两个端点的包围宽度都不超过 35 天|
|原候选应移除但没有合格替代目标|13|明确缺更早历史、日期冲突，或只核到不适合连续首周比较的有限测试|
|没有核实需要重锚|6|保留未知或已有日期支持；不凭异常时长推断更早付费日期|

33 是本次已冻结诊断审查的游戏数，不是对全部 Steam 游戏首发历史的全面认证。主采集若再产生新诊断，应另增状态并保持同一证据规则。

## 可直接采集和建模的 13 个新窗口

|app_id|游戏|本情景日历日 1|访问阶段|
|---:|---|---|---|
|232090|Killing Floor 2|2015-04-21|公开 Steam EA，发行商同时披露 USD 29.99|
|285920|TerraTech|2015-02-06|公开 Steam EA；此前存在付费 Beta|
|320240|We Happy Few|2016-07-26|公开 Steam EA；此前存在 backer pre-alpha|
|360170|How to Survive 2|2015-10-29|公开 Steam EA|
|360430|Mafia III|2016-10-07|原版付费 Steam 发行，早于 Definitive Edition 元数据日期|
|402710|Osiris: New Dawn|2016-09-28|公开 Steam EA，开发商 FAQ 披露 USD 24.99|
|454350|Days of War|2017-01-26|公开 Steam EA；精确首发价格未由本次一手材料核定|
|686810|Hell Let Loose|2019-06-06|连续公开 Steam EA；此前有付费预约有限 Beta|
|702890|BlazBlue: Cross Tag Battle|2018-06-05|发行商原始 Steam PC 发行公告，标准数字版 USD 49.99|
|1030210|Torchlight III|2020-06-13|公开 Steam EA，发行商披露 USD 29.99|
|1171690|Wayfinder|2023-08-17|公开出售 Founder Pack 的 Steam EA；首日服务器故障另留说明|
|1238810|Battlefield V|2020-06-11|原始 Steam Year 2 Edition 发行|
|1551360|Forza Horizon 5|2021-11-05|高级版连续提前解锁；官方 Steam 时刻为 04:01 UTC|

HLL、We Happy Few、TerraTech 的 EA 日期更早于原表中的正式版日期，但仍晚于已知某些付费测试或 backer 接触。此情景不把这些先前接触删除，也不把 EA 日期冒充最早首次付费。高级版提前游玩、付费 Beta、原版再发行均分别标识，不能全部写成 Steam Early Access。

## 未能形成新窗口也已有明确处置

Rust（2013-12-11）、Starbound（2013-12-04）、ESO（2014-07-17）、Reflex Arena（官方日历 2014-11-04）均早于现有历史覆盖。Injustice 2 官方原发行公告是 2017-11-14，历史却从 11-30 才开始；Battlefield 2042 已核高级版 2021-11-12 连续开放，但历史从 11-19 开始，均没有 day7 左包围点。它们不保留原晚锚充当“已校正”。

Gunfire Reborn 当前官方商店打印的 EA 日期为 2020-05-05，而官方 API 中 2020-05-24 UTC 的开发商公告称“今日开始 EA”。两者都早于旧 2021 正式版锚，但本轮没有任选其中之一补成确定日期。Reign of Kings、Life is Feudal、GTA IV 已核更早付费发行或销售，但没有用未经核定的具体初始日强造窗口。

Insurgency: Sandstorm、Vermintide 2、BATTLETECH 有开发商/发行商明确的付费预约或 backer 测试证据；有限测试、不同测试 app 和正式连续发行的可比性不能忽略，因此本情景移除旧晚窗，不强行补有限 Beta 的连续 60 日目标。

Secret World Legends 的同 app 存在旧付费游戏到免费重启的变化；原候选已经不满足历史正价格条件。其诊断并不为研究新增加一款付费销量样本。

Dawn of War III 的官方发布日期与主表一致，并有开放 Beta 记录；SCUM 主表已经使用 EA 初始日期。Elite Dangerous、Tap Heroes、Black Desert 未核到更早的付费 Steam 日期。Cultivation Tales 的官方商店与 UTC 元数据只有相邻一日差异，可能是时钟约定；没有把它升级成早一个发行阶段。

## 目标与时间定义

每个新窗使用 `verified_early_paid_calendar_day1_to_day7_v1`：声明的 UTC 日历日 1 的 00:00 到第 7 日的 23:59:59。预测时点是 `window_end + 1` 秒。打印的来源日期若没有精确时区，本情景将其赋给 UTC 日历是明确的分析假设。Forza 的官方精确 Steam 时刻也仅用于确定 UTC 日期；没有悄悄改成从 04:01 起滚动 168 小时。

目标仍是第三方累计 copies 估计的第 8—60 日增量，不是发行商实际净销量。对第 7、60 日分别取该日 00:00 之前最近左点和次日 00:00 及之后最近右点，以整个端点日作外包围。若累计过程在观测点之间单调，则

`lower = max(0, C60_left - C7_right)`，`upper = C60_right - C7_left`。

任何已观察到的区间内下降都使目标无效。不用中点替代标签。来源的无时区观测字符串按 UTC 解释仍是条件；“当时可构造标签”的保守代理为两个右包围点时间的较晚者，供时间切分 purge 使用。这不证明该历史估计或当前评论在当时已经实际公开可得。

所有行的 `first_paid_launch_verified`、`strict_original_training_ready`、`independent_actual_sales` 都为 False。异常时长只能暴露一些疑点，未异常的游戏也可能有未识别早期访问；此审查不提供剩余样本的首付认证。

## 文件、来源及合并规则

`all33_anchor_dispositions.csv` 是完整处置表；`all31_anchor_dispositions.csv` 保留最初 31 款子集。`verified_early_paid_all_date_target_states.csv` 保留 20 个可指定较早日期的有效/缺失目标状态。`verified_early_paid_replacement_targets.csv` 与 `verified_early_paid_review_windows.csv` 为同内容的 13 款目标和补采接口。独立采集结果应保存在 `completion_work/reviews/verified_early_paid_supplement/`，不得混入官方原窗口总数。

分析首先从主表移除 `verified_reanchor_required=True` 的 app，再按 app_id + window_id + 协议 + 起止时间加入评论完整的新窗；同一 app 的旧窗与新窗不能并存。沿用主实验已冻结日历切点。目标层面由 11,452 变为 11,439 仅是删去 26、再加回 13 的算术，最终模型样本还取决于首周采集完整性。

原始公开 store HTML、ISteamNews JSON、检索返回的一手网页内容和 HTTP 失败/重定向回执都保留在本目录。第三方媒体搜索命中不是日期断言依据。Arc 原文 URL 目前跳转新闻索引、EA Battlefield V 直接下载 404、部分页面直接 403；相应原发布者网页的检索内容已保存，回执明确保留限制，没有把重定向 HTML 冒充原文。API 同内容重复 gid 也不算独立来源。

`provenance_qa.json` 逐条检查新目标及缺失状态的原始 CSV 行、最近外包围、日期、单调性、标签可得时间、来源文件哈希、官方公告 gid、唯一 app/window，以及主表哈希未改。此 QA 没有读取最终模型测试分数或最后一批痛点人工评审标签。
