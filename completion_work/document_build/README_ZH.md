# 可编辑 Word 报告构建器

本目录只负责把最终 Markdown 转换为 Word，不读取数据、运行模型、改写正文或更改数值。沿用原稿的 [1]、[D1] 等编号引用、文献表和链接。

## 正式构建

在项目根目录执行：

    DOCUMENTS_SKILL_DIR=/home/agent/.codex/skills/builtins/documents \
      "$CODEX_PRIMARY_RUNTIME_PYTHON" completion_work/document_build/build_report_docx.py --render

当前指定运行时为：

    /opt/codex/runtimes/codex-primary-runtime/dependencies/python/bin/python3

使用运行时内的 python-docx 和 documents 技能页码 helper；渲染使用同一运行时和技能自带的 render_docx.py，后者选择运行时内的 LibreOffice。没有安装全局依赖。

默认输入是 completion_work/deliverables/steam_research_full_report_20261209.md；默认输出是同目录的 steam_research_full_report_20261209.docx。输入不存在、仍有双花括号占位符、含聊天专用引用标记，或者正式报告正文不足 6,000 个汉字，均会阻断构建。

可用 --source、--output 指定其他输入输出。内部小样例必须使用 --prototype，且输出路径必须处于隐藏目录，不能写到正式交付目录冒充最终文件。

## 保留和验证的内容

正文、标题及表格均为可编辑的 Word 原生结构。普通段落、六级 Markdown 标题、粗体/斜体、行内代码、编号及项目列表、代码块、管道表格、外部超链接和单独成段的本地图片受支持。表头跨页重复，数字列右对齐；图表按原图片嵌入，图注紧随图片，不声称图中数列是 Word 原生可编辑图表。嵌套列表、原始 HTML、远程图片和未导出的 Mermaid 会明确报错；不能静默丢弃。

字体采用 Times New Roman，中文指定 Noto Serif CJK SC。当前 LibreOffice 渲染环境将未安装的 Times New Roman 替代为 Liberation Serif；Word 中仍保存原西文字体设置。纸张采用 Letter，四边一英寸；正文 12 pt、1.1 倍行距，表格使用 9.5–10.5 pt。

保存后会从实际 DOCX 的 XML 重新读取每个正文/表格单元格文字，逐段与源文的可见文字比较，并检查编号引用次数、所有超链接目标和嵌入图片数量。检查不改变模型结果，也不替代研究事实审计。

## 构建回执与最终视觉检查

正式构建回执：

    completion_work/deliverables/steam_research_full_report_20261209.docx.build.json

主要字段包括 source_sha256、artifact_sha256、structure_qa、native_heading_count、figures、render_command、render_directory、rendered_pages。其状态保持 BUILT_AWAITING_VISUAL_REVIEW；程序不会自动宣称肉眼审阅完成。

使用 --render 后，每页 PNG 和中间 PDF 位于内部目录：

    completion_work/.final-docx-build/

逐页以正常阅读大小检查排版、缺字、表格换行、图文位置与页码，尤其是最后两页。最终视觉回执由审阅者写入：

    completion_work/qa/docx_visual_review.json

与 root 约定的最小字段：

    {
      "status": "PASS",
      "artifact_sha256": "最终 DOCX 的真实 SHA256",
      "rendered_pages": 0,
      "pages_reviewed": []
    }

上述 0 和空数组只是字段说明，不是最终验收结果；实际值必须是 N 及 [1, 2, ..., N]。还可记录缺字/重叠/裁切检查和渲染器信息。实际最终文档仍须重新渲染逐页审阅，不能复用内部样例的通过状态。

## 已完成的内部样例

内部文件保存在 document_build/.prototype/，不作为交付报告。五页样例覆盖中文/西文/公式符号、编号引用先于 Markdown 链接、两个外部链接、原生列表、26 行跨页表格和一张图。五页均已渲染并逐页查看。另验证了缺少输入和含未解占位符时不会创建目标 DOCX。

内部证据为 .prototype/format_probe.docx.build.json、.prototype/gate_checks.json 和 .prototype/prototype_visual_review.json。最终报告未到位前没有生成正式 DOCX。
