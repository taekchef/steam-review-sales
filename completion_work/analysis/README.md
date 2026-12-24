# 全量区间辅助研究与独立实际收入探索

本目录包含本轮新增的真实运行分析，而非只列出数据候选。原研究的 38 款试点保持不变。两条新分析目标分别是：

1. 原第 8–60 天窗口的第三方累计估计条件区间；
2. 另表财报披露的第 31–60 天 Steam 毛收入。

它们不能合成一列，也不能改名叫独立真实净销量。

## 可复算

在项目主目录中安装本目录 requirements.txt。先仅检查输入就绪状态，然后执行一键离线分析：

```sh
python completion_work/analysis/run_all_analyses.py --check-only
python completion_work/analysis/run_all_analyses.py
```

编排器仅运行最终采集/QA 标记已齐全的阶段，自动固定三个线程环境变量为 1，并保存 `orchestration_checkpoint.json` 和各阶段日志。输入与代码哈希相同且阶段已完成时会跳过，支持重复执行后续补齐阶段；`--watch` 可每 30 秒检查就绪标记并继续，但不会触发联网采集。另用 `--output-root /absolute/path/to/replay` 可以完整复算到新目录、保留当前结果；`--force` 强制重算。`--check-only` 只写就绪清单、不拟合模型。

各单独步骤也可依次运行：

```sh
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
python completion_work/analysis/run_interval_research.py
python completion_work/analysis/run_actual_income_exploration.py
python completion_work/analysis/run_actual_income_current_snapshot.py --reviews completion_work/reviews/actual_supplement --extra-targets completion_work/qa/911_operator_actual_income_addition.csv
python completion_work/analysis/run_provider_sensitivity.py
python completion_work/analysis/run_external_net_cases.py
python completion_work/analysis/run_early_paid_replacement.py
python completion_work/analysis/render_results.py
```

`run_interval_research.py` 默认只有当全量查询队列、正文导出和独立采集 QA 全部完成且 `primary_frame_ready.json` 存在时才允许运行；补集则要求各自的 `final_export_ready.json`。只有查询结束标志不足以启动正式模型。`--debug-partial` 只用于开发排错，其输出不可作为最终结论；交付最终结果不使用 debug_outputs。所有分析只读既有文件，不重新联网采集。

低维小矩阵拟合使用上述单线程 BLAS/OMP 设置，避免多线程调度开销。最终 `outputs/run_manifest.json` 保存实际线程环境、Python/主要数值库版本和运行时长；这不改变统计方案。

核心 `requirements.txt` 只包括离线 CSV 模型与图表依赖。若要重建 Parquet 来源表、重新读取/渲染 PDF 或重建 Excel，另安装 `requirements-optional.txt`：分别为本轮环境的 pyarrow 26.0.1、PyMuPDF 1.26.6、openpyxl 3.1.5。图表重新渲染还需要 Noto Sans CJK 字体；已交付的 PNG/SVG 可直接阅读。

完整目录依赖同级 `completion_work/reviews/`、`completion_work/targets/`、`completion_work/legacy_recovered/income15.csv`。原始 API 数据与来源在其各自目录保存。首次发售和历史时钟不能由这个模型自动证明。

## 方法

先读 `ANALYSIS_PLAN.md`。模型对整数估计销量的完整区间概率拟合，不回归区间中点。最终测试按发售日期留出；训练标签的最晚右包围时点早于验证或测试首个预测时点。该回溯模拟仍使用后来获取的估计历史及存续评论，不能称为当时可部署的实时回测。

`interval_model.py` 实现数值稳定区间似然、训练内预处理、正则化、区间可识别误差界与配对 bootstrap。点落入宽区间只能说明兼容，并不说明精确。

## 痛点编码与独立审查

`pain_features.py` 为冻结最终 v3 字典，保留 v2.0、v2.1 历史代码。文本输入限定英语、简中、繁中的 Steam 购买负评，创建/编辑时间均在首周内。正文只作透明规则弱标注，没有使用销量目标调词表，也不称为人工真值。

`pain_corpus.py` 是独立语料编排层，调用不变的冻结分类器；空白或缺失正文不赋标签、不进入痛点分母，时长资格保留。采集汇总与编排器分别核对全部稳定三语数和非空正文数，分类器及编排器哈希同时保存。

第一批 60 条用于开发审查，第二批 60 条在 v2.1 冻结后独立诊断，因召回不足而成为 v3 开发材料。最终另抽 60 个不同未见游戏、每款一条评论，对 v3 作一次独立验证；此后不据验证结果修改词典。所有原始 AI 判定、分歧和共识另存。两位审阅者均为 AI，不是两个人类。抽样总体是采集进行时冻结的可用正文池，不声称代表整个 Steam 或全部最终语料。

## 文件说明

- `outputs/interval_analysis_panel.csv`：一款一行、实际可用于指定区间情景的最终分析表。
- `outputs/all_history_joined_field_status.csv`：完整 15,161 历史编号的字段、未知和排除原因；没有因没进模型而消失。
- 各情景 `test_game_predictions.csv`：同一测试游戏下的逐模型预测、负对数似然及可识别误差界。
- 各情景 `split_manifest.csv`、`validation_tuning.csv`、`fitted_models.json`：日期切分、验证选参和最终系数。
- 各情景 `paired_comparisons.json`：基准与扩展模型在相同测试游戏上的配对差值。
- `outputs/annotation_game_split_audit.csv`：词典开发 68 个游戏、最终验收 60 个游戏与模型训练/验证/测试的交集；只在开发游戏进入主测试时追加排除敏感性。
- 各情景 `monthly_paired_differences.csv`：发行年月整块重抽样的可复算分组和，不将不等大小月份的均值直接等权。
- `actual_income/`：9 主样本、11 核实发售且近完整样本、12 包括早期 Alpha 日期冲突的宽敏感性；独立目标。
- `actual_income_current_snapshot/`：完整刷新后的收入四模型研究，以当前已核本体、日期和特征完整游戏为主组；旧固定范围与 911 争议另列。
- `outputs/provider_added_inputs/`：provider 假设首发日期的补充状态；中心、最早、最晚各一游戏一行，以原主切点附加检验，不把多个日期当成多个游戏。
- `external_net_sales/`：三款完全不在历史训练编号框的净售外部案例，分别按首周预测时点清除未来标签、固定 α=1 的四模型转移检验；逐案预测与误差界，不汇总有代表性的三款平均提升。
- `outputs/early_paid_replacement_inputs/`：有界来源核查确认的更早持续付费窗口，保留原主替换、新增可分析与去旧未补状态，不把 EA、高级版提前体验和限时 beta 混成同一种首次付费。
- `pain_*labels*.csv`、审查 JSON：测量判据与独立 AI 复核，均不是人类双盲标签。

原精确第 7/60 天端点、原真实净售样本量是否达标，须读取来源状态；这里完成对应辅助实验，不会据此自动勾选原题 5,000 款精确标签已完成。
