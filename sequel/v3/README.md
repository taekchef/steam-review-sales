# 续作是前作最好的广告，还是最大的对手？——剧情延续、玩法替代与系列游戏的长尾销量研究

[项目首页](../../README.md)　/　经济金融机器学习 · 第 11 组　/　V3 数据、代码与复现

[论文 PDF](delivery/第11组研究报告V3.pdf) · [论文 Word](delivery/第11组研究报告V3.docx?raw=true) · [论文全文](report/论文.md) · [汇报 PDF](delivery/第11组课堂主讲V3.pdf) · [汇报 PPTX](delivery/第11组课堂展示V3.pptx?raw=true) · [图表数据](delivery/图表底数与核对V3.xlsx?raw=true)

## 复现流程

使用完整仓库和 Python 3.12。V3 复用初版归档与 V2 的部分训练函数，进入本目录后即可运行。安装[固定版本依赖](requirements.txt)后，核验和训练均可离线完成。

```bash
# 从仓库根目录进入研究目录
cd sequel/v3
python -m pip install -r requirements.txt

# 校验文件完整性，按已保存的样本外预测复核结果
python -B check_files.py
python -B run.py --check
```

[主程序](run.py)首先核对初版和 V2，恢复 6 份归档至 `sequel/restored/`，随后检查样本划分、标签、首选命中、交易量和图表。核验通过时，末行以 `Completed V3` 开头。

| 任务 | 在 `sequel/v3/` 中执行 | 输出 |
|---|---|---|
| 核验文件 | `python -B check_files.py` | 对照 [SHA-256 清单](V3SUMS.sha256) 检查原始版本 |
| 复核已保存的预测 | `python -B run.py --check` | 重新计分并检查样本外约束，无需训练 |
| 复训一个测试折 | `python -B report/check_charts.py --refit-example` | 复现 2019 年第 3 折中两款游戏的预测概率和一次错误改选 |
| 完整重训 V3 | `python -B run.py --jobs 2` | 重建候选集和特征，重估模型并更新预测与分析表 |

复训示例需先完成核验。完整重训支持 1–4 个并行任务，会重写 V3 结果，建议在独立副本中执行。前两版只读，早期模型可单独按 [V2 方法](../v2/README.md)复现。

## 代码与证据索引

下表对应[论文](report/论文.md)的实证章节。所有链接均指向仓库内的程序、已保存的输入或结果。

| 研究环节 | 实现 | 数据与检验 |
|---|---|---|
| 样本构建与匹配 · §3–4 | [数据整理](policy/data.py) · [系列判定](policy/links.py) · [配对复核](report/check_charts.py) | [输入数据](policy/inputs/) · [样本覆盖](policy/support.csv) |
| 特征与样本划分 · §5 | [特征工程](policy/features.py) · [时间与实体隔离](../v2/forecast/train.py) | [训练与测试记录](policy/folds_joint.csv) · [模型参数](policy/README.md) |
| 双任务预测 · §6 | [逻辑回归与提升树](policy/fit.py) · [同候选集训练](policy/paired.py) · [聚类重抽](../v2/forecast/score.py) | [逐款预测](delivery/287组逐款预测.csv) · [配对增益](policy/paired.csv) |
| 跨期变化 · §7–10 | [改选分解](drift/run.py) · [共同候选比较](policy/bridge.py) | [方法](drift/METHOD.md) · [前后期差异](policy/joint_bridge.csv) · [逐步分解](policy/joint_shift.csv) |
| 特征消融与排序 · §11–12 | [特征消融](policy/factor.py) · [成对排序](../v2/forecast/train.py) · [模型评价](policy/evaluate.py) | [消融结果](policy/ablation.csv) · [模型得分](policy/scores.csv) · [配对差值](policy/changes.csv) |
| 价格与促销 · §13 | [美加报价](policy/quotes.py) · [预测基准](mechanisms/benchmark.py) | [报价覆盖](policy/quote_support.csv) · [稳定价格样本](policy/quotes.csv) · [预测误差](mechanisms/prediction_errors.csv) |
| 互补、替代与时点 · §14–16 | [同场比较](mechanisms/channels.py) · [同价匹配](mechanisms/twins.py) · [跨期抵消](mechanisms/timing.py) | [关系编码](mechanisms/evidence.csv) · [分组对照](mechanisms/mechanisms.csv) · [累计销量](mechanisms/volume.csv) |
| 系列内部需求分配 · §17 | [分层预测](../v2/allocation/fit.py) · [跨系列迁移](../v2/allocation/transfer.py) | [方法](../v2/allocation/README.md) · [样本外得分](../v2/allocation/results/scores.csv) |
| 真实成交 · §18–20 | [俄罗斯零售](markets/run.py) · [两阶段预测](markets/forecast.py) · [美国购买面板](usa/run.py) | [成交量](markets/results/coverage.csv) · [排序](markets/results/ranking.csv) · [系列份额](markets/results/allocation.csv) · [成交价](usa/price_checks.csv) |

## 主结果与统计口径

对[逐款预测](delivery/287组逐款预测.csv)按上架月和发行标签分组。基准与扩展模型分别选择增长概率最高的旧作，按实际增长与否计分。并列时均分权重，各组等权。扩展模型仅增加同系列标记。

| 预测目标 | 基准命中 | 加入系列标记 | 由错转对 | 由对转错 | 净增命中 |
|---|---:|---:|---:|---:|---:|
| 月均在线人数增长 | 153 | 167 | 28 | 14 | **14** |
| 估算销量增长 | 155 | 156 | 2 | 1 | **1** |

**增益差**为 (14 − 1) ÷ 287，即 4.53 个百分点。按发行标签对两项任务同步整组重抽 2,000 次，95% 置信区间为 [0.66, 8.65]。改用长历史和系列交互项时，增益差为 3.48 个百分点，区间为 [−0.71, 7.72]。

- **样本口径。** 959 对用于上架前后同发行商比较。原档和更新档的双任务完整测试组分别为 281 组与 287 组，两档共有 203 组可用于固定候选比较。单任务的月均在线、月峰值和估算销量分别有 903、2,280 和 742 组，样本有重叠。
- **训练约束。** 给定计划上架月、标题与发行关系，动态特征最晚取至上架前第 2 月。按年向前测试并隔离发行商、已知系列和游戏编号。上架前月单列为预热期。回溯档案仍可能受后期活跃度和历史修订影响。
- **评估指标。** 首选命中率衡量单个推荐位的选择表现。AUC 衡量跨候选的区分能力，Brier 分数衡量概率误差。分层销量模型另报告每款游戏的平均绝对误差。

<details>
<summary><strong>跨期变化、经济机制与外部检验</strong></summary>

### 2021 年前后的预测变化

更新档前期 129 组、后期 158 组。在线命中率增益从 7.75 降至 2.53 个百分点，后期减前期为 −5.22 个百分点，95% 区间为 [−13.22, 2.34]。后期改选更频繁，但改错次数从 3 次增至 11 次。

在两档共有的 203 组中，原档增益降幅为 17.79 个百分点。只保留共同候选后降幅为 8.77 个百分点。原档后期 903 条系列候选中仅 5 条上市不足两年，其他旧作中历史模型的首选也更常增长。样本构成和竞争者表现都影响这一比较，尚不足以确定全市场偏好在 2021 年突变。

[特征消融](policy/complement.csv)显示，后期 1,167 组月峰值样本中，短历史模型加入系列标记后少命中 0.5 次，长历史模型多命中 45 次。月均在线与估算销量没有稳定复现这一模式。该分析属于探索性检验。

### 需求机制

- **剧情与玩法。** [同场比较](mechanisms/README.md)显示，剧情直连和玩法相似均未稳定预测补购。新版能接替核心用途时，12 场中旧作相对在线表现均转弱，后三个月相对早期变化为 −0.589 对数点。进一步调整历史同期后只余 8 场，Holm 校正后的 p 值由 0.016 升至 0.155。
- **购买时点。** [跨期检验](mechanisms/timing.csv)将早期定义为上架前月及当月。以早期销量优势的 ±25% 为接近抵消的范围，383 对早期领先样本中有 16 对在一年后落入该区间。
- **价格。** 美国和加拿大合计新增 3,250,276 条未带 Action 标签的市场游戏月报价。事后使用同期价格、折扣与促销天数可降低短期误差，使用事前预测的折扣概率时改善不稳定。

### 真实成交与系列需求分配

[俄罗斯 1C](markets/README.md) 广义非动作类成交 357,450 件，去重后净增 114,342 件。[美国购买面板](usa/README.md)同期新增 476 件。俄罗斯 6,116 条时间与系列双重留出记录中，先预测是否成交、再预测成交后是否增长的两阶段模型，在排名前 10% 的记录中命中率为 47.0%，随机选择为 27.3%。与直接预测增长的树模型相比，Brier 分数改善的区间包含零。

16 场年度换代中有 14 场出现系列总销量上升、旧作销量下降。严格匹配后，旧作相对增长概率差接近零。Steam 的 446 场多旧作分层预测中，单款平均绝对误差从 5,650 份降至 4,595 份，按月重抽的改善区间包含零。

</details>

## 数据来源与图表复现

- **Steam 与价格。** [数据说明](policy/README.md)列出上游快照版本及处理方法。Gamalytic 销量由相邻月初累计估算值差分后折算到 30 天。美加报价为地区标价与促销记录，不能直接替代实付价格。
- **交易数据。** 仓库包含[俄罗斯汇总输入](markets/frozen/)和[美国货号周数据](usa/sku_weeks.csv.gz)。研究复现使用冻结输入。美国个人原始交易和俄罗斯逐笔交易记录未随仓库分发。
- **首页图。** [绘图程序](report/overview.py)从复原的月度配对数据重算图 A，从双任务结果表读取图 B。完成离线核验后，另安装 Matplotlib 3.10.8 并配置支持中文的字体，运行 `python -B report/overview.py` 即可生成[概览图](report/preview/overview.png)。常规核验与模型重训无需绘图库。
- **补充材料。** [离线预测演示](delivery/一个推荐位.html?raw=true)可直接用浏览器打开。[图表核验程序](report/check_charts.py)复核事件曲线、加权 ROC 和单折预测。[论文排版](report/word.py)使用 python-docx，[工作簿生成](report/workbook.sh)使用 Node 与 Artifact Tool。
