#!/usr/bin/env python3
"""Package post-delivery replay and visual checks without changing frozen inputs."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEST = HERE / 'deliverables'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def main():
    required = [
        HERE / 'qa/offline_replay_qa.json',
        HERE / 'qa/final_numerical_qa.json',
        HERE / 'qa/report_visual_review.json',
        HERE / 'qa/presentation_visual_review.json',
        HERE / 'qa/docx_visual_review.json',
    ]
    for path in required:
        result = read(path)
        if not (result.get('pass') is True or result.get('status') == 'PASS'):
            raise RuntimeError('Final validation has not passed: ' + str(path))
    core_members_checked = 0
    for archive in sorted((DEST / 'packages').glob('steam_research_replay_core_*_20261209.zip')):
        with zipfile.ZipFile(archive) as z:
            names = [n for n in z.namelist() if n.startswith('PACKAGE_PART_MANIFEST_replay_core_')]
            if len(names) != 1:
                raise RuntimeError('Expected exactly one core package manifest')
            for item in json.loads(z.read(names[0]))['files']:
                path = ROOT / item['path']
                if path.stat().st_size != item['bytes'] or sha(path) != item['sha256']:
                    raise RuntimeError('Frozen core source changed after packaging: ' + item['path'])
                core_members_checked += 1
    if core_members_checked == 0:
        raise RuntimeError('No frozen core package was found')
    pdf_receipt = read(DEST / 'steam_research_full_report_20261209.render.json')
    ppt_receipt = read(DEST / 'presentation_receipt.json')
    docx_receipt = read(DEST / 'steam_research_full_report_20261209.docx.build.json')
    pdf_pages = sorted((DEST / 'report_rendered_pages').glob('page-*.png'))
    ppt_pages = sorted((HERE / '.final-deck-build').glob('slide-*.png'))
    docx_pages = sorted((HERE / '.final-docx-build').glob('page-*.png'))
    if len(pdf_pages) != pdf_receipt['pages']:
        raise RuntimeError('PDF page render count mismatch')
    if len(ppt_pages) != ppt_receipt['slides'] or not ppt_receipt.get('allSlidesRenderedFromFinalPptx'):
        raise RuntimeError('Finalized PPTX slide render count mismatch')
    if len(docx_pages) != docx_receipt['rendered_pages'] or not docx_pages:
        raise RuntimeError('Final DOCX page render count mismatch')
    for qa_name, artifact_name, count, reviewed_key in [
        ('report_visual_review.json', 'steam_research_full_report_20261209.pdf', pdf_receipt['pages'], 'pages_reviewed'),
        ('presentation_visual_review.json', 'steam_research_defense_20261209.pptx', ppt_receipt['slides'], 'slides_reviewed'),
        ('docx_visual_review.json', 'steam_research_full_report_20261209.docx', docx_receipt['rendered_pages'], 'pages_reviewed'),
    ]:
        visual = read(HERE / 'qa' / qa_name)
        if visual.get('artifact_sha256') != sha(DEST / artifact_name):
            raise RuntimeError('Visual review does not refer to the final artifact: ' + qa_name)
        if sorted(set(visual.get(reviewed_key, []))) != list(range(1, count + 1)):
            raise RuntimeError('Visual review must cover every final page or slide: ' + qa_name)
    files = set(required + pdf_pages + ppt_pages + docx_pages)
    files.update(p for p in (HERE / 'qa').glob('*.json') if p.is_file())
    files.update(p for p in (HERE / 'qa').glob('*.md') if p.is_file())
    files.update((DEST / 'packages').glob('package_receipt_*.json'))
    files.update([
        DEST / 'steam_research_full_report_20261209.render.json',
        DEST / 'presentation_receipt.json',
        DEST / 'steam_research_full_report_20261209.docx.build.json',
        DEST / 'report_source_manifest.json',
        HERE / '.final-deck-build/render_provenance.json',
    ])
    target = DEST / 'packages/steam_research_final_validation_20261209.zip'
    if target.exists():
        raise FileExistsError('Preserve the previous validation package before replacement')
    members = []
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(files):
            before = p.stat()
            rel = str(p.relative_to(ROOT))
            if p.parent == HERE / '.final-deck-build':
                rel = str(Path('completion_work/qa/presentation_rendered_slides') / p.name)
            elif p.parent == HERE / '.final-docx-build':
                rel = str(Path('completion_work/qa/docx_rendered_pages') / p.name)
            record = {'path': rel, 'bytes': before.st_size, 'sha256': sha(p)}
            z.write(p, arcname=rel)
            after = p.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise RuntimeError('Validation source changed while packaging: ' + rel)
            members.append(record)
        manifest = {
            'purpose': 'Post-package offline replay verification, independent numerical QA, and final PDF/DOCX/PPTX visual proof. Extract with the other packages at the common root.',
            'model_inputs_changed_after_core_packaging': False,
            'frozen_core_members_checked_against_original_sha256': core_members_checked,
            'native_powerpoint_opened': False,
            'files': members,
        }
        z.writestr('PACKAGE_PART_MANIFEST_final_validation.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(target) as z:
        if z.testzip() is not None:
            raise RuntimeError('Final validation ZIP failed CRC verification')
    receipt = {
        'filename': target.name, 'bytes': target.stat().st_size,
        'sha256': sha(target), 'members': len(members),
        'pdf_pages': len(pdf_pages), 'pptx_slides': len(ppt_pages), 'docx_pages': len(docx_pages),
        'crc_verified': True, 'all_required_validation_passed': True,
        'frozen_core_members_checked_against_original_sha256': core_members_checked,
    }
    (DEST / 'packages/final_validation_package_receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2))
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
