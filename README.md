# 表面好评率会骗人吗？

经济金融机器学习期末小组项目 · 2026 年 12 月

拿到一款 Steam 游戏的首周评论数和好评率后，再看给差评的玩家玩了多久、抱怨了什么，能否更准确地预测第 8–60 天的销量？

**在 2,281 款较晚发售的测试游戏中，新增信息只让第三方销量估计区间的拟合略有改善。** 发行商披露的收入和净销量案例还不足以证明，这些信息能稳定提高对真实销量的预测能力。

[阅读正式报告](completion_work/deliverables/steam_research_full_report_20261209.md) · [Word 报告](completion_work/deliverables/steam_research_full_report_20261209.docx) · [答辩演示文稿](completion_work/deliverables/steam_research_defense_20261209.pptx) · [下载复算数据和原始证据](https://github.com/taekchef/steam-review-sales/releases/tag/data-20261209) · [小组空间与 PDF](https://chatgpt.com/space/page_68c9b73b9928819185fa3cb4a433e915)

## 正式研究 · 12 月 9 日

| 要查看的内容 | 文件 |
| --- | --- |
| 如何划分样本、构建模型和比较预测 | [分析代码](completion_work/analysis/) · [研究设计](completion_work/analysis/ANALYSIS_PLAN.md) · [主要结果](completion_work/analysis/RESEARCH_RESULTS_ZH.md) |
| 11,398 款游戏的解释变量、销量区间和样本划分 | [建模数据](completion_work/deliverables/game_level_model_data_20261209.csv) · [字段说明](completion_work/deliverables/MODEL_DATA_README_ZH.md) |
| 14,958 款游戏的首周评论汇总和各阶段样本量 | [首周评论](completion_work/reviews/firstweek_counts.csv) · [样本覆盖](completion_work/registry/coverage_summary.csv) |
| 收集过程与结果核查 | [评论采集](completion_work/reviews/) · [销量证据](completion_work/targets/) · [核查脚本](completion_work/qa/) · [AI 辅助记录](completion_work/AI_ASSISTANCE_RECORD.md) |

### 离线复算

登录有本仓库读取权限的 GitHub 账号，下载[核心包 01](https://github.com/taekchef/steam-review-sales/releases/download/data-20261209/steam_research_replay_core_01_20261209.zip) 和[核心包 02](https://github.com/taekchef/steam-review-sales/releases/download/data-20261209/steam_research_replay_core_02_20261209.zip)（共 532.54 MiB）。这两包已包含复算所需的代码、输入和对照结果。

1. 把两份 ZIP 原名放进同一个空文件夹，分别解压到该文件夹并保留原压缩包。确认 `completion_work/` 与 `fullscale_work/` 并列。
2. 激活 Python 3.12 虚拟环境，在上述文件夹中执行以下命令。验证脚本会另建副本，重跑六组分析，并与交付结果比较。

```sh
python -m pip install -r completion_work/analysis/requirements.txt
python completion_work/verify_offline_replay.py --packages .
```

运行成功时终端显示 `PASS`，核对记录保存在 `completion_work/qa/offline_replay_qa.json`。需要追溯原始数据时，见[发布页的来源证据、评论包和校验清单](https://github.com/taekchef/steam-review-sales/releases/tag/data-20261209)。分项分析和报告重建见[复算说明](completion_work/RUN_ALL.md)。

## 早期试验 · 12 月 8 日

[38 款游戏的试验记录](PILOT.md)使用逐日销量估计。对应的代码、数据和输出留在根目录的 [Code](Code/)、[data](data/)、[expansion](expansion/) 和 [results](results/) 中，`pilot-20261208` 分支保留当时的版本。

两轮研究的原始提交均已保留。正式版归档中的作者标识记录 AI 辅助研究过程，组员贡献以实际分工为准。
