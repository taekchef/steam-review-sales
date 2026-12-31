# AI 交互记录

经济金融机器学习 · 第 11 组 · 2026 年 12 月 28 日至 29 日

**续作是前作最好的广告，还是最大的对手？——剧情延续、玩法替代与系列游戏的长尾销量研究**

[项目首页](../README.md) · [下载 Word 版](第11组_AI交互记录.docx?raw=true) · [数据与复现](../sequel/v3/README.md)

本记录节选自第 11 组与 OpenAI Codex 的项目会话。小组提出研究问题、验证要求和修改意见。AI 参与数据处理、代码编写与运行、模型比较、论文起草和汇报材料修订，并协助整理本记录。

共选取 10 个任务片段，部分来自同一轮会话。记录 01 至 06 保留小组原文，07 至 10 概括任务背景。AI 回复均为连续原文节选，仅移除排版标记。核对说明为整理时补写，依据所列版本的程序与结果。

下列日期按原会话轮次的开始时间（UTC）标注。提交链接指向相应研究成果的存档版本。

## 研究设计与预测目标

### 01　同一候选集上的双任务检验

**小组原文节选**　为什么续作能够重新激活旧作的游玩热度，却未必带来新增购买？

> **AI 回复节选**　固定 281 个发行商月、4,472 个候选后，加入系列标记对在线命中率的帮助比对增销高 8.90 个百分点，95% 区间为 2.86 到 14.72 点。到后三个月，这个差距接近零。

**核对说明**　在 V2 原始样本中，在线增长预测的命中次数从 146 增至 169，估算销量增长预测从 151 降至 149。两项增益之差为 25 ÷ 281。该差值衡量选款准确率，不能解释为玩家回流或付费转化率。

2026-12-28　·　[配对检验](https://github.com/taekchef/steam-review-sales/blob/da99a27ae60bc2f1d22d709d4160f916c816ab1a/sequel/v2/forecast/paired.py)　·　[原始结果](https://github.com/taekchef/steam-review-sales/blob/da99a27ae60bc2f1d22d709d4160f916c816ab1a/sequel/v2/forecast/paired.csv)　·　[da99a27](https://github.com/taekchef/steam-review-sales/commit/da99a27ae60bc2f1d22d709d4160f916c816ab1a)

### 02　销量水平与销量增量

**小组原文节选**　深化剧情延续、玩法替代、折扣、产品生命周期和系列内部需求分配的量化研究。

> **AI 回复节选**　同时发现，437场有唯一销量冠军的上架中，222场的增量冠军另有其作。这让系列内部需求分配成为了一个独立、有经济意义的预测问题。

**核对说明**　446 场上架包含多款旧作，其中 9 场的旧作在随后三个月估算销量均为零。其余 437 场中，销量最高者与增量最高者有 222 场不同。分层模型先估计系列旧作的合计销量，再分配至单款。两个目标分别计分。

2026-12-28　·　[分层模型](https://github.com/taekchef/steam-review-sales/blob/da99a27ae60bc2f1d22d709d4160f916c816ab1a/sequel/v2/allocation/fit.py)　·　[事件统计](https://github.com/taekchef/steam-review-sales/blob/da99a27ae60bc2f1d22d709d4160f916c816ab1a/sequel/v2/allocation/results/diagnostics.csv)　·　[模型得分](https://github.com/taekchef/steam-review-sales/blob/da99a27ae60bc2f1d22d709d4160f916c816ab1a/sequel/v2/allocation/results/scores.csv)　·　[da99a27](https://github.com/taekchef/steam-review-sales/commit/da99a27ae60bc2f1d22d709d4160f916c816ab1a)

## 跨期变化与模型检验

### 03　2021 年前后预测增益的变化

**小组原文节选**　重点查清为什么2021年后系列信息的预测增益明显减弱

> **AI 回复节选**　固定两档共同的 203 个发行商月，仅调整候选名单，预测增益降幅就从 17.79 点缩至 8.77 点。

**核对说明**　在新旧两档共有的 203 组中，统一候选名单使原档降幅缩小 9.02 个百分点。另在更新档全部 287 组中，在线增益从 7.75 降至 2.53 个百分点。后期减前期为 −5.22 个百分点，95% 置信区间为 [−13.22, 2.34]。现有证据不足以认定 2021 年是统一转折点。

2026-12-28　·　[样本对照](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/bridge.py)　·　[分期估计](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/joint_bridge.csv)　·　[逐步分解](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/joint_shift.csv)　·　[ac74d98](https://github.com/taekchef/steam-review-sales/commit/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3)

### 04　历史窗口与特征消融

**小组原文节选**　机器学习仍是主线，严格做样本外验证，保留负结果

> **AI 回复节选**　在 2021 年后的 1,167 个测试组中，短历史模型加入系列标记几乎没有改善，长历史模型加入相同标记却多命中 45 次。

**核对说明**　上述结果只针对 2021 年起的月峰值在线人数。历史窗口较短时，命中次数由 630.5 变为 630，首选并列时均分权重。较长窗口下，命中次数由 655 增至 700，再加入交互项后降至 693。月均在线人数和估算销量未稳定呈现相同规律。

2026-12-28　·　[特征消融](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/factor.py)　·　[比较结果](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/ablation.csv)　·　[基期门槛](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/scale.csv)　·　[ac74d98](https://github.com/taekchef/steam-review-sales/commit/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3)

## 经济机制与成交数据

### 05　用途替代与需求提前释放

**小组原文节选**　进一步区分剧情互补、玩法替代和需求提前释放。

> **AI 回复节选**　12 场可比上架中，新版能够接替旧版核心用途时，旧作的相对在线表现从预热期到随后三个月 12 场全部转弱，多重检验校正后 p＝0.016。

**核对说明**　控制往年同期变化后仅余 8 场，校正后 p 值升至 0.155。剧情直连对补购的预测也随参照组改变。另在 383 对早期估算销量领先的样本中，以早期优势的 ±25% 为容差，一年后仅 16 对接近等量抵消。

2026-12-28　·　[机制估计](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/mechanisms/mechanisms.csv)　·　[同期调整](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/mechanisms/same_titles.csv)　·　[累计量核对](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/mechanisms/volume.csv)　·　[ac74d98](https://github.com/taekchef/steam-review-sales/commit/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3)

### 06　第三方估算与独立成交记录

**小组原文节选**　大规模扩充非动作类游戏的真实销量和同期价格

> **AI 回复节选**　Steam 全球销量继续采用第三方估算，真实成交独立验证。

**核对说明**　俄罗斯 1C 广义非动作类样本含 357,450 件有价成交，较前版去重后新增 114,342 件。美国面板同期新增 476 件。俄罗斯样本用于四周销量预测检验，美国新增样本用于分析成交价格分布。美加商店报价与买家实付价分列，避免重复计算。

2026-12-28　·　[俄罗斯成交](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/markets/results/coverage.csv)　·　[美国价格](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/usa/price_checks.csv)　·　[商店报价](https://github.com/taekchef/steam-review-sales/blob/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3/sequel/v3/policy/quote_support.csv)　·　[ac74d98](https://github.com/taekchef/steam-review-sales/commit/ac74d98753cbfe3ba19c5766decd20a1bdb1e5c3)

## 样本复核与图表修订

### 07　核对更新样本中的首选命中次数

**任务背景摘述**　修订数据与方法说明，区分同厂配对差异和样本外增益。

> **AI 回复节选**　我用 4,715 条逐款预测重新核算了命中数，在线从 153 次增至 167 次，估销量从 155 次增至 156 次。

**核对说明**　按发行标签和上架月分组，以各模型首选的实际增长标签计分。更新样本的增益差为 (14 − 1) ÷ 287，即 4.53 个百分点。记录 01 的 8.90 个百分点对应原样本，两个样本有重叠，不能合并。

2026-12-28　·　[逐款预测](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/delivery/287%E7%BB%84%E9%80%90%E6%AC%BE%E9%A2%84%E6%B5%8B.csv)　·　[汇总结果](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/policy/paired.csv)　·　[核验程序](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/verify.py)　·　[8fed5b6](https://github.com/taekchef/steam-review-sales/commit/8fed5b6a0c0c715feb7c4579f65991e5e44b575d)

### 08　图表舍入误差的发现与修订

**任务背景摘述**　修订案例图表，核对图中读数与正文所列增长率。

> **AI 回复节选**　直接用图上的整数反算，《生化危机0》的增幅会显示成 42.2%。我核对了原始月均值，实际增幅是 42.2569%，按一位小数应为 42.3%。

**核对说明**　对照上架前第 4 至第 2 个月和上架后第 1 至第 3 个月，月均估算销量分别约为 8,856.7377 和 12,599.3225 份。若先取整再计算，结果约为 42.2491%。使用未舍入数计算，并在最后一步保留一位小数。

2026-12-28　·　[逐月原值](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/mechanisms/twin_months.csv)　·　[论文表 1](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/report/%E8%AE%BA%E6%96%87.md)　·　[8fed5b6](https://github.com/taekchef/steam-review-sales/commit/8fed5b6a0c0c715feb7c4579f65991e5e44b575d)

## 模型评价与代码复现

### 09　排序模型与概率模型的评价

**任务背景摘述**　让机器学习贯穿汇报，通过可视化说明模型选择依据。

> **AI 回复节选**　已把 18,042 条样本外预测画成 ROC 曲线，并和首选命中率放在相邻两页。月均在线任务里，成对排序更常选中会增长的旧作，等权集成对全部候选的区分能力更强。

**核对说明**　在 903 组月均在线测试中，成对排序与等权集成分别命中 551 组和 537 组。首选命中率相差 1.55 个百分点，95% 置信区间为 [−0.86, 4.08]。两者的加权 AUC 分别为 0.656 和 0.695。模型优劣随评价目标而变。

2026-12-28　·　[模型得分](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/policy/scores.csv)　·　[差异区间](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/policy/changes.csv)　·　[曲线复核](https://github.com/taekchef/steam-review-sales/blob/8fed5b6a0c0c715feb7c4579f65991e5e44b575d/sequel/v3/report/check_charts.py)　·　[8fed5b6](https://github.com/taekchef/steam-review-sales/commit/8fed5b6a0c0c715feb7c4579f65991e5e44b575d)

### 10　代码归档与复现入口

**任务背景摘述**　核实代码是否入库，完善数据、方法和结果的查阅入口。

> **AI 回复节选**　我已从 GitHub 直接读到训练、排序、双任务预测和真实销量检验脚本。

**核对说明**　离线核验按已保存的预测重新计分。另行复训 2019 年第 3 折，确认加入系列标记后，在线增长首选从 Trip to Vinelands 变为 UBERMOSH，但仅前者实际增长。这个误判案例与总体命中率改善同时保留。

2026-12-29　·　[运行入口](https://github.com/taekchef/steam-review-sales/blob/a7bbf40beccd79e90fbbbebccbe80e61322c87ac/sequel/v3/run.py)　·　[案例复训](https://github.com/taekchef/steam-review-sales/blob/a7bbf40beccd79e90fbbbebccbe80e61322c87ac/sequel/v3/report/check_charts.py)　·　[逐款记录](https://github.com/taekchef/steam-review-sales/blob/a7bbf40beccd79e90fbbbebccbe80e61322c87ac/sequel/v3/delivery/287%E7%BB%84%E9%80%90%E6%AC%BE%E9%A2%84%E6%B5%8B.csv)　·　[a7bbf40](https://github.com/taekchef/steam-review-sales/commit/a7bbf40beccd79e90fbbbebccbe80e61322c87ac)

## 核验范围

本次整理重新运行了文件校验、样本外结果核验与单折案例复训。完整模型训练及各版本的来源说明见[复现指南](../sequel/v3/README.md)。
