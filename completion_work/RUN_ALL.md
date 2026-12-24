# 复现与交付说明

本文档对应 2026-12-09 的完整公开数据研究。最终是否完成以 `analysis/outputs/run_manifest.json`、评论导出完成标记及交付清单为准，任何带 `debug` 或 `partial` 标记的目录都不用于最终结论。

## 1. 交付范围

完整研究报告、答辩演示文稿和数据结果已经由同一组冻结输出生成。研究分别保留原38款日度第三方估计试点、完整历史帧的条件销量估计区间、发行商实际披露的第31—60日Steam毛收入，以及三款第8—60日独立披露净售外部案例。它们不拼成同一训练目标。三款外部案例含来源图表和日期不确定性，只逐款评价，不报告平均增益。

轻量复算包保留建模所需冻结输入和代码，适合重跑模型。完整证据包额外保留公共来源档案、API响应、发行商PDF、日期证据及原始行引用，适合追溯。所有路径保留项目结构，解压后应在同时包含 `completion_work` 与 `fullscale_work` 的根目录运行命令。

## 2. Python 分析

Python版本与依赖记录在 `analysis/requirements.txt` 以及交付环境清单。核心计算使用NumPy、pandas、SciPy、scikit-learn；Parquet读写需要pyarrow，图形使用Matplotlib。

```bash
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
python completion_work/build_project_registry.py
python completion_work/build_deliverables.py
DOCUMENTS_SKILL_DIR=/home/agent/.codex/skills/builtins/documents "$CODEX_PRIMARY_RUNTIME_PYTHON" completion_work/document_build/build_report_docx.py --render
python completion_work/render_report_pdf.py completion_work/deliverables/steam_research_full_report_20261209.md completion_work/deliverables/steam_research_full_report_20261209.pdf
```

这些命令读取冻结输入并在输出目录重建结果，不重新访问Steam。主分析拒绝在全部队列和文本导出完成之前产生正式结果。提供者日期情景必须在官方主分析之后运行，它使用同一时间切点；每个情景一款游戏只有一行。

重新执行会重写相应的派生输出。若要保留交付时的字节级快照，请在解压副本中运行，并先核对清单。数值优化及浮点库版本不同可能导致最后几位变化，应同时核对样本、方向、误差量级与收敛状态，不能只比较文件哈希。

## 3. 进一步来源核查

完整证据包中的 `targets/scripts/verify_target_provenance.py` 可以把目标的端点引用逐项对回原月度CSV和官方JSON。评论目录内的独立审计脚本从缓存响应重算汇总、负评完整性和稳定文本，不只对生成表自检。`qa/` 保留独立公式、时间切分与最终结果审查。

本轮200款已有评论缓存仍引用 `fullscale_work/launch/` 下的原响应。这些原响应包含在完整证据包中，不能只移动新目录后宣称来源已经自包含。轻量包不承担全部原始回执复核，但必须能从冻结特征输入复算模型。

## 4. 授权日度历史接入

`targets/scripts/collect_authorized_gamalytic_history.py` 默认只生成或检查队列，不执行受限历史批量请求。按已有日期与正价格形成的暂定成熟队列共有112,945款，尚未逐款确认首发付费与游戏类型；11,452款已具有条件区间的游戏优先，不以5,000条截断。

只有在已经拥有合法授权和对应历史范围后，才按该脚本帮助使用 `GAMALYTIC_API_KEY` 环境变量运行。凭据不得写入代码、数据包、提交历史或对话记录。401或403必须停止；重试、分页与缓存并不解决权限不足。若已有后台CSV或历史导出，可以在本地接入并验证端点、平台、币种、退款与DLC范围，而不必购买任何服务。

取得接口访问不等于取得全部合格标签。完整性验收仍要求相同发售锚、同一平台本体、两个目标日期以及可解释的实际/估计口径；仍未取得的记录继续保留未知。

## 5. 报告与可编辑演示文稿

Markdown是完整报告源稿，PDF是带可选取文本及链接的阅读版本，Word文档提供原生可编辑标题、正文和表格并嵌入图表。三个版本沿用同一正文、数字和编号引用。Word构建使用python-docx，渲染验证使用文档技能helper和当前环境的LibreOffice；最终PDF采用这份经过结构校验的Word的同源导出，再用PyMuPDF渲染全部页图。初版Story渲染发现跨页表头背景遮字问题，已弃用该阅读版本。相关环境与命令详见document_build/README_ZH.md。图表由结果文件产生，没有用图像生成模型生成数值图。

演示文稿由 `presentation_build/build_final_deck.mjs` 和 `deck_lib.mjs` 使用 `@oai/artifact-tool` 构建。其依赖来自当前运行环境的Node运行包；若在其他电脑重建，需要安装同一工具与中文字体。已交付PPTX本身可在支持的演示软件中编辑，不需要先运行构建器。数值图为原生图表，附带嵌入数据与来源说明，表格为原生可编辑表格。

演示文稿构建器使用 `CODEX_PRIMARY_RUNTIME_NODE`、`CODEX_PRIMARY_RUNTIME_NODE_MODULES`、`CODEX_PRIMARY_RUNTIME_PYTHON` 指定运行环境，并调用本环境的排版与包结构检查器。因此跨环境更便捷的研究复现入口是Python模型及结果表；完整重建同样的PPTX需要对应的演示工具环境。不能把这项环境依赖省略后声称任意机器一条命令即可重建所有版式。

## 6. 课程材料与真实完成状态

报告正文超过6000汉字；完整字数和页数在报告生成回执中。答辩页附讲稿提示和来源。数据、代码、结果和AI辅助记录一同交付。当前版本控制记录只记录本轮实际产生的提交，不伪造更早协作历史。

本项目的成员姓名、真实分工、人工复核、组内互评、正式提交日期和课程平台提交，需要团队依据实际情况完成。本次没有向教师或团队成员发送消息，也没有声称已经完成课程外部提交。已完成的公开数据实验不自动勾选原5,000款同窗口日度估计标签目标，也不代替另建100—300款独立实售的要求。

## 7. 文件包与最后一轮验收

文件名含 `replay_core` 的包保存离线建模输入，含 `source_evidence` 的包保存历史来源与发行商证据，含 `review_evidence` 的包保存原始评论响应。每个文件都是可以独立打开的普通ZIP，不是需要拼接的分卷格式。若有同组多个编号，应全部解压到同一个项目根目录。只重跑模型时取得全部 `replay_core` 即可；重新核对原始响应时还需要全部证据包。

每个包内的 `PACKAGE_PART_MANIFEST_*.json` 记录成员路径、字节数和SHA-256。包外的交付清单另记录整个ZIP的校验值。最终验证包保存完成打包之后的独立数值审查、解压副本复算与报告/幻灯片逐页渲染证据，不改动已经冻结的模型输入。

本轮离线验收实际解压了交付用核心ZIP，逐文件校验后，在禁用Python互联网连接的副本里执行六组分析入口。验收比较全部情景逐游戏预测、汇总指标、配对区间、实际收入与外部净售结果；比较详情以 `qa/offline_replay_qa.json` 为准。它验证当前环境中冻结数据和模型代码的复算，不保证未来重新联网采集仍得到同一快照。

`qa/final_numerical_qa.json` 记录独立的数值、样本切分和标签时间检查。PDF、Word和PPTX均保存了最终文件的全部页面渲染；PPTX还通过包结构、原生图表与表格检查，但没有声称已在微软PowerPoint桌面程序中打开测试。Word的正文、引用、链接和图表数量另有保存后结构核对。

## 8. 查看真实代码版本记录

交付的Git bundle是本地仓库的完整可移植历史，可以离线恢复：

```bash
git clone completion_work/deliverables/steam_research_code_history.bundle research-code-history
git -C research-code-history log --oneline
```

提交记录从本轮真实保存代码时开始，作者明确标识为AI辅助研究。它用于追踪方法冻结、交付修正和最终实现，不表示团队在更早日期已经做过这些提交，也不替代成员实际分工记录。
