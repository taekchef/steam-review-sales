#!/usr/bin/env python3
"""Copy authored code and documentation into an isolated local Git workspace."""
from pathlib import Path
import shutil,json,hashlib
HERE=Path(__file__).resolve().parent
DEST=HERE/'.version-control'
PATTERNS=['**/*.py','**/*.mjs','**/*.md','analysis/requirements*.txt']
def main():
    DEST.mkdir(exist_ok=True)
    files=set()
    for pattern in PATTERNS:files.update(p for p in HERE.glob(pattern) if p.is_file())
    files={p for p in files if p.name not in ['prototype.mjs'] and not any(part.startswith('.') or part in {'__pycache__','node_modules','checkpoints','packages','report_visual_review_versions','docx_visual_review_versions'} or part.startswith(('debug_','pain_debug')) for part in p.relative_to(HERE).parts)}
    report=HERE/'deliverables/steam_research_full_report_20261209.md'
    if report.exists():files.add(report)
    receipts=[]
    for p in sorted(files):
        rel=Path('completion_work')/p.relative_to(HERE);dest=DEST/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
        receipts.append({'path':str(rel),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    (DEST/'README.md').write_text('''# Steam 评论与销售研究代码版本\n\n本仓库是2026-12-09本轮实际工作的代码与文档快照。提交记录如实产生，没有补造早期历史。作者标识为AI辅助研究，不代表团队成员的个人贡献确认。\n\n完整数据、模型输入和原始来源随对应研究数据包交付。将数据按原结构放在包含completion_work与fullscale_work的项目根目录，再按completion_work/RUN_ALL.md离线复算。\n''')
    (DEST/'CODE_SNAPSHOT_MANIFEST.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2))
    print(json.dumps({'workspace':str(DEST),'files':len(files)},ensure_ascii=False))
if __name__=='__main__':main()
