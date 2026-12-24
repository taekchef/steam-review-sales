# 剩余首发锚不明游戏的 provider 日期补充

本补充保留官方 UTC 主表与其 11,452 个区间候选不变，对原 15,161 历史框中修正后仍被首发锚问题挂起的 **112 款**逐款给出处置。provider 日期均为条件情景，未被认定为官方初始付费日期。

## 全量处置结果

| 层级 | 数量 | 含义 |
|---|---:|---|
| 被处置的 held 游戏 | 112 款 | 无一从状态表消失 |
| 有历史正价、本体身份与 provider 日期范围 | 60 款 | 共 90 个可能的日历日期窗口 |
| 至少一日期有双端点目标 | 58 款 | 请求完整采集其 88 个首周窗口 |
| 已有目标的补采窗口 | 81 个 | 其余 7 个为 EBOLA 3 的精度范围边缘，目标明确缺失 |
| 预先固定的附加情景样本 | 52 款 | 中心日、最早日、最晚日各一款一行 |
| 仅作诊断但仍补采 | 6 款 | 同日/不足一周日期位移、provider 内部日期倒序或范围无法完整包围 |
| 所有允许日期均无双端点 | 2 款 | Last Devil、Towerborne；保留缺口，不伪填标签 |

53 款只有一个打印精度日历日，4 款的日期范围跨度 1–3 天；另 EBOLA 3 的源科学计数法日期在“正负一个打印单位”假设下覆盖 2022-08-20 至 2022-09-12，共 24 天。全范围保留，未缩为一个伪精确中心日。这个精度守卫只是明确假设，并非已验证的日期误差上限。

## 52 款分析情景的固定规则

要求官方本体、历史正价、provider 精度范围完整可包围；provider 最晚可能首日须比被挂起官方日早超过 7 天，以避免只移动一两天而未处理已知更早公开可玩的冲突；provider 首日不得晚于其正式发行日。该规则仍不证明初发锚真实，因此只用于 provider 敏感性。

三份 `provider_center_targets_analysis.csv`、`provider_earliest_targets_analysis.csv`、`provider_latest_targets_analysis.csv` 各含相同 52 个 app ID，每份每款只出现一次。与官方主样本 app ID 不重叠，可以在各个预先声明的敏感性情景中附加，沿用主样本的日历训练、验证和测试切点。不得把同一款的多个日期当作独立游戏叠入一份训练集，也不得事后挑选表现最好的日期作为“真实”日期。

每个日期的目标均从原月度观察独立重算：day1 为该假设发行日，day7 与 day60 分别为第 6、59 个日历偏移；先用目标整日两侧观察包围，再在累计估计单调假设下计算 `[max(0,L60-U7), U60-L7]`。不插值、不取中点、不外推。每个端点保留原文件、行号、观察时刻与估计值；标签可得时间取两个右包围时刻的最大值。

## 与评论采集、模型的接口

`provider_supplement_windows.csv` 是 58 款、88 窗口的完整补采队列。`window_id` 唯一，格式 `providerfirst_<appid>_<YYYYMMDD>`。协议为 `provider_firstReleaseDate_utc_calendar_day1_to_day7_v1`，起止值为相应 UTC 零点至第七天 23:59:59。官方协议与本协议分开；正文、计数、时长和痛点必须同时按 app ID、window ID、起止边界配对。

`auxiliary_interval_analysis_candidate` 在补充表固定为 False，以避免旧主模型无意接收；声明的补充情景显式读取 `provider_initial_sensitivity_candidate`。来源时钟仍是假设为 UTC 的无时区字符串，真实净售、独立实售、退款定义、当时公开可得性和初始付费日都未因此得到验证。

`all_held112_dispositions.csv` 保存完整游戏处置；`provider_all_date_target_states.csv` 保存 90 个日期的状态；三份 `*_all.csv` 保存 58 款中心/最早/最晚状态，包括 6 款诊断。`summary.json`、`provenance_qa.json` 和 `manifest.json` 支持复核。原官方主表 SHA-256 保持 `534ad55b0773ef89507a560b96c16c60f0be4ce9c1ffa0f5f959f811a89b7f29`。
