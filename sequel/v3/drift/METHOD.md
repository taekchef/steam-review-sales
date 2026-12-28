# 复算方法与结果导航

## 运行

从仓库的 `sequel` 目录运行，保留原分卷、第二版预测和美区历史价文件。脚本只在第三版的 `drift/results/` 里重建 CSV。无需网络或模型重训。

```bash
python -B restore.py --verify
python -B restore.py
cd v3
python -B drift/run.py
cd drift
sha256sum -c SHA256SUMS
```

若只核对已保存的结果，在 `v3` 下运行 `python -B drift/audit.py`。已测环境为 Python 3.12、pandas 2.2.3、NumPy 2.3.5、scikit-learn 1.8.0。不同数值库的浮点末位可能有差异。

## 样本与代码

- [data.py](data.py) 读取 `../restored/第11组-多市场研究复算包.zip`（相对 `v3`）中的游戏表、月度估销量与在线表和初版预测。又读取 [第二版样本外预测](../../v2/forecast/README.md) 及 [美区历史价](../../v2/pricing/us.csv.gz)。主模型使用 blend_history 和 blend_family。其他变量、时间切分及发行商隔离沿用各自归档规则。第二版无缺失的当月评分组有 activity 771 组（至 2025 年 9 月）、sales 742 组（至 2024 年 9 月）、both_a 281 组、both_s 304 组（后两种至 2024 年 6 月）。成对检验只留两项当月结果完整的 281 组，后 1 至 3 月两项完整的另有 256 组。legacy_a 与 legacy_s 各复核原来的 295 组。
- [all_blocks.csv.gz](results/all_blocks.csv.gz) 以 sample、block 为键。complete 要求场内每一款都能计分。n 为候选款数，k 为系列款数，late 表示 2021 年起。hist 与 series 是基础及增强模型，后接 _m 和 _o 时限定在系列与非系列候选中挑选。old 为 Steam 编号，p 为所选模型给出的概率，y 为上架当月是否高于自身前第 4 至第 2 月均值。所有主集成的首选在 10⁻¹⁰ 容差内均唯一。switch 表示首选换了游戏，into 表示由非系列换为系列，gain 为增强模型减基础模型的命中差，brier_gain 为原概率误差减新概率误差。两者为正均表示改善。
- [compare.py](compare.py) 生成 [逐年结果](results/periods.csv)、[时期差](results/contrasts.csv)、[换选方向](results/switches.csv)、[分解](results/mechanisms.csv) 及 [分解区间](results/component_ci.csv)。第一个分解以换选率乘每次换选净命中率。对任意两期，频率项用两期净命中率平均数乘频率变化，收益项用两期频率平均数乘净命中率变化。若只分解换入系列的决策，保留其余换选净贡献。第二个恒等式以 M、O 表示场内系列与非系列的均匀抽取命中率，N 表示基础模型选中的最佳非系列候选的实际命中，H、F 表示两模型的实际命中。则 F−H=(M−O)−(N−O)+(N−H)+(F−M)。所有“最强对手”按事前历史得分指定。
- [bounds.csv](results/bounds.csv) 为冻结首选的漏测界限。两模型选同一游戏时差值恒为零，否则把未知的新增首选结果置零、未知的原首选结果置一得到下界，反向为上界。771 组完整的在线测试来自 886 组，只有 15 组无法确定增益。其中早期全体界限为 6.14 至 7.52 点，近期 2.62 至 4.72 点，时期变化为 −4.90 至 −1.41 点。该范围仅反映这些已知样本中的缺失结果，不表示抽样置信程度，也不能补出档案里从未出现的产品。
- [candidates.py](candidates.py) 生成 [编号进出档案](results/archive_flow.csv)、[候选年龄结构](results/ages.csv)、[固定得分重选](results/restricted.csv)、[两样本衔接](results/bridge.csv) 及 [同组衔接区间](results/bridge_contrasts.csv)。首度可见的年份仅指快照内第一条月记录。重选时只留各侧至少一款的发行商月，same_titles 要求该旧作两期均出现，same_role 进一步要求两期在相同身份下均出现。not_action 排除无标签候选，not_action_incl_unknown 则保留。新旧两套候选在 268 个共同发行商月中按编号、关系与结果逐条校验。先固定宽样本分数换名单，再固定名单换模型，后一步同时变更训练池和输入，不能单独归给某一特征。衔接贡献随调整顺序变化。
- [composition.py](composition.py) 输出 [发行商分解](results/decomposition.csv)、[平衡后差异](results/balanced.csv)、[平衡诊断](results/balance_check.csv) 和 [分组结果](results/strata.csv)。先去除仅早期出现的标签，以共同标签两期平均权重计算组内变化，以平均命中差计算权重变化，最后加入仅近期出现的标签。common_equal 给每个共同标签相同权重，common_overlap 令每标签两期均按两期样本数的调和均值加权。
- catalog 用两期合并记录、标准化特征和 L2 逻辑回归（C=1）估计一组属于近期的概率 p，给早期记录权重 p，近期记录权重 1−p，再分期归一。变量含候选款数、系列款数、两侧年龄、规模、基期斜率和波动、月份正余弦、六月十二月、六类品类、版本、编号与登记占比。cohort 只用数量与历史，rival_balance 还加入原模型的两侧最高分和原首选身份。common_catalog 在共同发行标签内加入发行商哑变量。common_calendar_ex_post 再加入剔除全部测试旧作与上新编号后的同月游戏增长率，仅作事后诊断。平衡度以各加权均值差除合并未加权标准差。双指标 catalog 将列入变量的最大绝对标准化差从 1.15 压至 0.05，但发行商权重总变差从 0.44 升到 0.71。加入发行商哑变量后，两期有效样本数只有 40 和 38，最大标准化差仍为 0.44。共同支持有限，不能据此声称已排除构成影响。
- [interactions.py](interactions.py) 输出 [算法对比](results/algorithms.csv)、[在线与估销同组时期差](results/dual_drift.csv)、[分组差异检验](results/interactions.csv)、[转入系列后的误差](results/incoming.csv)。gap 为增强模型对新选及原首选的概率差，surprise 为实际净命中减 gap，两项比较同一对游戏。cut 表示无同日冲突的美区上架月均价较自身基期低至少 10%，两者有任一报价不完整就单列。它不进入模型。分组的交互差直接使用两组各自的近期减早期，再作 A 减 B，合并重抽保留发行商月份的交叠。
- [稳健性](results/stability.csv)、[留一](results/leave_one.csv) 与 [切分年份](results/cutoffs.csv) 覆盖疫情期间、促销月、系列款数、版本与时点等变化。所有分层只改变测试计分或选款范围。历史概率、学习参数、权重和候选定义均未随重抽重估。

重抽按发行标签、自然年月或自然季度分别整群有放回抽取 5,000 次，种子 20261228。每次对同一组保存两模型。跨期比较保留同一发行标签在两期的全部记录。以 2.5% 和 97.5% 分位数列区间，若某个重抽单元分母为零则该次不参与分位数计算。按不同维度重抽各处理一种依赖。原研究已见过历史得分，未预注册切分或调整多重比较。所有预测和重加权分析都不能识别曝光、折扣或上架的因果效应。
