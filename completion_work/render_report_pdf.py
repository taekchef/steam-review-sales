#!/usr/bin/env python3
"""Publish selectable PDF from the verified, identically sourced Word render."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parent

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--docx', type=Path)
    parser.add_argument('--render-dir', type=Path, default=ROOT / '.final-docx-build')
    args = parser.parse_args()
    source = args.source.resolve()
    text = source.read_text()
    if re.search(r'\{\{[A-Z_]+\}\}', text):
        raise RuntimeError('Refusing unresolved manuscript placeholders')
    han = len(re.findall(r'[\u4e00-\u9fff]', text.split('## 参考资料')[0]))
    if han < 6000:
        raise RuntimeError('Course report body has fewer than 6000 Chinese characters')
    docx = (args.docx or args.output.with_suffix('.docx')).resolve()
    receipt_path = docx.with_suffix('.docx.build.json')
    if not receipt_path.exists():
        raise FileNotFoundError('Build and render the final Word document first: ' + str(receipt_path))
    build = json.loads(receipt_path.read_text())
    if build['source_sha256'] != sha(source) or build['artifact_sha256'] != sha(docx):
        raise RuntimeError('Word must use the exact final Markdown and DOCX bytes')
    if not build['structure_qa'].get('pass') or not build.get('rendered_pages'):
        raise RuntimeError('Word structure and all-page render must pass first')
    rendered = args.render_dir.resolve() / (docx.stem + '.pdf')
    if not rendered.exists():
        raise FileNotFoundError('Verified Word PDF render is missing: ' + str(rendered))
    doc = fitz.open(rendered)
    if len(doc) != build['rendered_pages']:
        raise RuntimeError('DOCX and PDF page counts differ')
    extracted = '\n'.join(page.get_text() for page in doc)
    for marker, count in build['structure_qa']['numbered_citation_marker_counts'].items():
        if extracted.count(marker) != count:
            raise RuntimeError('PDF numbered reference count mismatch: ' + marker)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(rendered, args.output)
    if sha(rendered) != sha(args.output):
        raise RuntimeError('PDF copy differs from the verified Word export')
    proof = args.output.parent / 'report_rendered_pages'
    proof.mkdir(exist_ok=True)
    # This folder contains only disposable previews produced by this tool.
    for previous in proof.glob('page-*.png'):
        previous.unlink()
    for i, page in enumerate(doc):
        page.get_pixmap(matrix=fitz.Matrix(1.3, 1.3)).save(proof / f'page-{i+1:02}.png')
    receipt = {
        'source': str(source), 'source_sha256': sha(source),
        'output': str(args.output.resolve()), 'artifact_sha256': sha(args.output),
        'body_chinese_characters': han, 'pages': len(doc),
        'text_extract_characters': len(extracted), 'rendered_all_pages': True,
        'rendering_method': 'LibreOffice PDF export from structurally verified DOCX; PyMuPDF renders page previews',
        'source_docx': str(docx), 'source_docx_sha256': sha(docx),
        'source_docx_render_pdf_sha256': sha(rendered),
        'source_docx_build_receipt_sha256': sha(receipt_path),
        'all_numbered_reference_counts_preserved': True,
        'pdf_link_count': sum(len(page.get_links()) for page in doc),
        'native_microsoft_word_opened': False,
    }
    args.output.with_suffix('.render.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    print(json.dumps(receipt, ensure_ascii=False))

if __name__ == '__main__':
    main()
