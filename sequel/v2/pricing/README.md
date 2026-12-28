# 如何区分历史报价、当期促销和真实购买

研究中的价格是平台当日可见报价。成交者支付的金额可能受渠道、地区、兑换和捆绑等因素影响。美区月表和加区月表分别与同一份全球估销量匹配。两地信息有相关性，不能把它们合并成两份销量样本。

## 输入和重建

| 来源与固定版本 | 匹配及核对 |
|---|---|
| [YN2TB 美元清洗档](https://github.com/YN2TB/Steam-Sales-Prediction/blob/04b60a00e0d09dd3f7d319c69ded51b089a389c1/data/processed/history_cleaned.parquet) | 全表 4,204,305 条变价记录，检查商店为 Steam、币种为 USD。按数字商品编号与原档在线或销量游戏取交集，截止 2025 年 9 月保留 1,489,031 条，1,184,236 个游戏日。 |
| [Arya Sardesai 加元展示序列](https://github.com/Arya-Sardesai/Steam-SaleWaitingGame/tree/d13a9b865eb051c783d5dcc4ab3a1b74aa62852a/site/data) | 读取 64 个 JSON 分片中的阶梯价格历史。以 2016-01-01 加日偏移为日期，分除以 100 得加元。同范围内 1,224,071 条，1,216,409 个游戏日。原作者已处理用于展示，可能舍去短暂变化。 |
| [Sorokin 原研究日面板](https://github.com/dmsorokin/Steam_Discounting/blob/bc408113e33651957c719c3d4e7f483bdbcfbd47/Build/Output/panel.Rda) | 2017 年起按日序号重建，交叉检查星期和游戏日唯一性。只用每一天都有价格的月份作外部核验。 |

美、加数据来自 IsThereAnyDeal 的历史记录。同价、同折扣、同日重复记录先去重，美元常规价无效或促销价超常规价一美分以上的报价先作缺失处理。同一日多种报价按价格再按折扣从低到高取一条，保留冲突标记。日值需在 0.01 到 500 当地货币单位内，百分比折扣在 [0,100) 内。美、加分别有 5,723 和 6,627 个冲突日，另有 167 和 534 个选中值未通过有效性检查。

每日只用当天或更早的最近一次记录，遇到无效记录不沿用更早报价。含变价日，原价最多延续 180 天、折扣价最多 31 天。仅保留每一天都能定价的月份。计算范围从 2015 年 1 月至 2025 年 9 月，个别档案开始较晚。

| 月表列 | 含义 |
|---|---|
| id、t | Steam AppID 及从 1970 年 1 月算起、从零开始的月号 |
| usd 或 cad | 日价的自然月均值，按日等权 |
| cut、share | 平均折扣深度，单位为百分点。后者为处于折扣的日数占比，范围 0 至 1 |
| max_age、conflict | 月内所用报价最久距当天几天，以及是否存在继承自冲突记录的价格 |

[覆盖表](coverage.csv) 的 post=False 要求基期三个月与上架月齐备，post=True 再要求随后三月齐备。matched 要求相关旧作和对照都满足条件。配对 959 组里，可同时核价的从原来 104 组扩大到美区 664 组、加区 716 组。[重叠核对](agreement.csv) 用另一档正价格为分母，美区对原档 20,035 个重叠月和另一研究的 4,869 个重叠月，有 94.2% 和 96.5% 相差不超过 5%。未覆盖月份不填零。

## 两项机器学习实验

- [mixture.py](mixture.py) 在只要求估销量历史的任务里，先去掉研究目录内所有新旧编号、共同发行标签及登记系列，按编号固定偏移每四个月抽一次。训练首阶段提升树预测当月美区均价比基期低逾一成的概率 q。每年更新一次，标签截止上一年 11 月。输入含年龄、上架月份、近 12 个月内可见报价、均价斜率、极值及上年同期折扣。缺失特征填 −1。
- 第二阶段用较早上架的历史，按同样的年度与隔离折拟合条件概率。plain 为完整销量特征，rich 加入价格历史。分别把降价状态设为 0、1 取得 p0、p1，再用 mix = p0 + q × (p1 − p0)。revealed 事后代入实际状态。任何两种状态的差都可能含营销计划的影响。
- [mixture.csv](mixture.csv) 中 ex_ante 仅要求历史报价完整与目标有值，observed 要求上架月也能核价。目标 cut 指是否降价，y 指当月估销量是否超过基期。比较使用每个发行商月等权的 Brier，change 为前者减参照，负值表示改善。逐条预测和每年外部训练规模见 [mixture_predictions.csv.gz](mixture_predictions.csv.gz) 与 [external_folds.csv](external_folds.csv)。
- [value.py](value.py) 另在双指标历史齐备、当期可见的同一批候选上比较模型。分开给出历史价格、当月价格变化、折扣深度与折扣日占比变化、同期在线或销售变化。对当月目标，所有当期信息都只能用来解释差异。[scores.csv](scores.csv) 中 clean 要求四个月份无冲突且报价未满 90 天。逐条记录在 [pred.csv.gz](pred.csv.gz)。
- [price_pairs.csv](price_pairs.csv) 给出 959 对的价格比与结果差。[cross_region.csv](cross_region.csv) 列全两边各降、平、升等组合。固定效应、年龄、内容和促销的进一步检验见 [机制附录](../mechanisms/README.md)。

## 重做月表

常规离线重算直接读取 us.csv.gz、ca.csv.gz、sorokin.csv.gz。若从原始档重建，在 v2 目录已执行 prepare.py 后，另装 PyArrow 与 pyreadr，并使用 Git 读取上述固定提交。build.py 内记录美元和 R 文件的 SHA-256。上游历史可能经过事后订正。

```bash
python -B pricing/build.py
# 如果本地已有三个固定版本的目录，也可以使用
python -B pricing/build.py --local /path/to/repositories
```

执行其中一条会改写本版三份派生月表。核对后用 python -B run.py 更新其余结果。美国消费者与俄罗斯零售的交易档单独处理，见 [真实订单附录](../markets/README.md)。
