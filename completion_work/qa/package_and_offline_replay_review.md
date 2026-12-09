# 轻量复算包及最终验收检查

本次只检查打包、复算和验收脚本的依赖闭包与覆盖，没有读取最终模型输出或最后一批痛点评审内容。

## 已发现并已修复的阻断点

原 `package_research.inventory()` 把 `targets/ea_playtime_diagnostic` 整目录分到 source_evidence，而第六组 `run_early_paid_replacement.py` 必读其中的 `all33_anchor_dispositions.csv` 和 `verified_early_paid_replacement_targets.csv`。仅解压 replay_core 会缺文件。

root 已修改为仅原响应 `raw` 归证据包，派生 CSV/JSON/README 归 core。我实际调用只读 inventory，对 23 个现有关键依赖逐个核验：六个入口脚本、公共模型模块、冻结词典、三份抽样清单、主目标、旧收入、911、新外部三案、三个 provider 目标和早付费两表都在 replay_core。详细结果为 `package_dependency_inventory_review.json`。评论语料、汇总和最终 ready 标记按相同目录规则位于 core；它们仍需最终采集完成后由实际离线运行验证。

## 另外两项具体复算覆盖问题已修复

1. 复算副本最初同时解压了交付的既有生成结果。若某个应生成的文件在本轮没有被重写，比较可能误用解压出的旧文件。应在专用且有标识的 replay 副本内移除 `analysis/outputs`、`analysis/actual_income`、`analysis/actual_income_current_snapshot`、`analysis/external_net_sales` 四个生成目录，再依赖前一条命令新生成的主面板运行后续脚本。原项目和交付包不删。
2. 六条命令中虽运行旧实际收入脚本，但原比较清单没有任何 `analysis/actual_income/*_predictions.csv`。应加入三个旧收入逐游戏预测，以及旧/当前收入 summary 的样本数、指标和配对不确定性字段；只比较当前快照逐游戏预测不能覆盖全部六组研究交付。

建议最终 `check_complete()` 明确确认六组的必要产物及已完成状态。原门槛只查看主 `run_manifest` 的全量采集标记及外部案例数，不能单独保证后续三个 provider 和早付费模型也已经落盘。

修订后的代码已经逐项只读复核：复算器先核验交付包全部文件的 SHA256，再仅在带专用标识的解压副本中删除上述四个结果目录；六条命令顺序重新生成结果。比较清单已加入旧收入全部逐游戏预测，并对旧收入和当前收入 `summary.models` 的所有字段逐项比较。打包完成门槛现在要求全部声明的主/补充情景完成、三组旧收入、五组当前收入各四模型、三个外部案例各四次拟合成功，以及最终独立数值 QA 通过。情景命名和产物路径与六个入口脚本相符。

因此本次静态交付审查的三个实质缺口均已闭合。当前状态为 `PASS_static_replay_closure_and_coverage`；这不代表尚未执行的最终离线复算已经通过。

## 已确认合理的部分

ZIP 每一分包有文件大小和 SHA256 清单，解压前防止路径越界，写包后做 CRC；打包前后检查输入大小与修改时间。独立原响应包和评论响应包仍可在同一根目录恢复。`verify_offline_replay.py` 在专用工作目录顺序运行六组入口，统一单线程，安装 Python IPv4/IPv6 connect 拦截；这里证明的是这些只读本地研究脚本的离线复算，不应把它说成附带独立操作系统/依赖运行时。

最终验收包要求离线复算、独立数值核验、PDF 和 PPTX 四份 QA 均通过，并检查最终 PDF 页数、PPTX 渲染页数，明确未在原生 PowerPoint 中打开。它是核心包之后的验证补充，不替代冻结输入包。最终通过状态应以修复后的实际运行回执为准。
