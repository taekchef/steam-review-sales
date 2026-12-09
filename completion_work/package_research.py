#!/usr/bin/env python3
"""Package a completed run into a replay core and complete source-evidence parts.

Each part is a normal independent ZIP. Extract all parts at the same root.
No artifact is called final while the review or analysis completion gate is open.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import platform
import sys
import time
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
DEST=HERE/'deliverables'
PACKAGES=DEST/'packages'
MAX_COMPRESSED=260*1024*1024

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()

def read(path):return json.loads(Path(path).read_text())

def is_temporary(path):
    parts=path.parts
    return any(x.startswith('.') or x in {'__pycache__','node_modules','deps','checkpoints','packages','report_rendered_pages','report_visual_review_versions','docx_visual_review_versions'} for x in parts) or any(x.startswith(('debug_','pain_debug','performance_')) for x in parts) or path.suffix in {'.pyc','.log'} or path.name.startswith(('prototype','report_layout_test'))

def inventory():
    groups={'replay_core':[],'source_evidence':[],'review_evidence':[]}
    for p in HERE.rglob('*'):
        if not p.is_file() or p.is_symlink():continue
        r=p.relative_to(ROOT);local=p.relative_to(HERE)
        if is_temporary(local):continue
        if local.parts[0]=='deliverables' and p.suffix=='.zip':continue
        if local.parts[0]=='presentation_build' and p.suffix=='.pptx':continue
        if local.parts[0]=='reviews' and any(x=='raw' or x.startswith('game_state') for x in local.parts):
            group='review_evidence'
        elif local.parts[0]=='actual_sources' or (local.parts[0]=='targets' and any(x in {'raw','actual_source_expansion'} for x in local.parts)) or (local.parts[0]=='qa' and 'external_net_sales_sources' in local.parts):
            group='source_evidence'
        elif local.parts[0]=='deliverables' and p.name in {'DELIVERY_MANIFEST.json','DELIVERY_README_ZH.md','PACKAGE_FILE_MANIFEST.json'}:
            continue
        else:group='replay_core'
        groups[group].append(p)
    baseline=ROOT/'fullscale_work'
    for p in baseline.rglob('*'):
        if not p.is_file() or p.is_symlink():continue
        local=p.relative_to(baseline)
        if is_temporary(local) or local.parts[0]=='deliverables':continue
        if p.suffix=='.zip':continue
        group='replay_core' if local==Path('registry/all_source_appids.parquet') else 'source_evidence'
        groups[group].append(p)
    return {k:sorted(set(v))for k,v in groups.items()}

def check_complete():
    prog=read(HERE/'reviews/progress.json')
    if not prog.get('queue_finished') or not prog.get('final_export') or prog['completed_games']!=14958:
        raise RuntimeError('All 14,958 primary-frame review windows must finish before final packaging')
    primary_audit=read(HERE/'reviews/independent_recompute_qa.json')
    if not primary_audit.get('pass') or primary_audit.get('partial_run_allowed') or primary_audit.get('states_audited')!=14958 or primary_audit.get('remaining_queue')!=0:
        raise RuntimeError('Full independent review audit must pass before packaging')
    gap_audit=read(HERE/'reviews/gap_raw_coverage_qa.json')
    if not gap_audit.get('pass'):
        raise RuntimeError('Independent raw-response gap coverage audit must pass before packaging')
    for name in ['actual_supplement','provider_supplement','external_net_supplement','verified_early_paid_supplement']:
        sub=read(HERE/'reviews'/name/'completion.json')
        ready=read(HERE/'reviews'/name/'final_export_ready.json')
        if not sub.get('queue_finished') or not ready.get('full_frame_export_complete') or not ready.get('bounded_gap_verification_complete'):
            raise RuntimeError('Supplement incomplete: '+name)
        audit=read(HERE/'reviews'/name/'independent_recompute_qa.json')
        if not audit.get('pass'):raise RuntimeError('Independent review QA failed: '+name)
    run=read(HERE/'analysis/outputs/run_manifest.json')
    if run.get('debug_partial') or not run.get('full_collection_finished'):
        raise RuntimeError('Completed full model run required')
    experiments=read(HERE/'analysis/outputs/all_experiment_summaries.json')
    required_scenarios={'main_all_widths_complete','provider_added_center','provider_added_earliest','provider_added_latest','verified_early_paid_anchor_replacement'}
    completed={x['scenario'] for x in experiments if x.get('status')=='completed'}
    if required_scenarios-completed or any(x.get('status')!='completed' for x in experiments):
        raise RuntimeError('Every declared analysis scenario must finish before packaging')
    old_income=read(HERE/'analysis/actual_income/summary.json')
    if len(old_income.get('models',[]))!=3:
        raise RuntimeError('All three preserved actual-income analyses are required')
    current_income=read(HERE/'analysis/actual_income_current_snapshot/summary.json')
    income_scenarios={'current_verified_basegame_complete','fixed9_main','fixed11_near_complete','fixed12_earlier_alpha_sensitivity','fixed12_plus_911_scope_sensitivity'}
    expected_income={(s,m) for s in income_scenarios for m in ['baseline','plus_playtime','plus_pain','full']}
    actual_income={(x['scenario'],x['model']) for x in current_income.get('models',[])}
    if actual_income!=expected_income:
        raise RuntimeError('All five current actual-income cohorts and four models are required')
    if read(HERE/'analysis/external_net_sales/summary.json').get('n_cases')!=3:
        raise RuntimeError('All three external cases required')
    with (HERE/'analysis/external_net_sales/case_predictions.csv').open() as f:
        external=list(csv.DictReader(f))
    if len(external)!=12 or any(x['fit_success'].lower()!='true' for x in external):
        raise RuntimeError('All twelve external case models must fit successfully')
    final_qa=read(HERE/'qa/final_numerical_qa.json')
    if not (final_qa.get('pass') is True or final_qa.get('status')=='PASS'):
        raise RuntimeError('Independent final numerical QA is required before packaging')
    for name in ['steam_research_full_report_20261209.md','steam_research_full_report_20261209.pdf','steam_research_full_report_20261209.docx','steam_research_defense_20261209.pptx','steam_research_code_history.bundle']:
        if not (DEST/name).is_file():raise FileNotFoundError(name)
    if read(HERE/'registry/summary.json')['all_candidates_retained']!=142633:
        raise RuntimeError('Full candidate registry required')
    return prog,run

def write_group(group,paths):
    reports=[];z=None;members=[];index=0;target=None
    def close_part():
        nonlocal z,members
        manifest={'group':group,'part':index,'files':members,'extract_to_common_project_root':True}
        z.writestr('PACKAGE_PART_MANIFEST_'+group+f'_{index:02d}.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        z.close()
        with zipfile.ZipFile(target) as check:
            corrupt=check.testzip()
            if corrupt:raise RuntimeError('ZIP CRC failure: '+corrupt)
        receipt={'group':group,'part':index,'filename':target.name,'bytes':target.stat().st_size,'sha256':sha(target),'members':len(members),'uncompressed_bytes':sum(x['bytes']for x in members),'crc_verified':True}
        reports.append(receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)
        z=None;members=[]
    for p in paths:
        if z is None:
            index+=1;target=PACKAGES/f'steam_research_{group}_{index:02d}_20261209.zip'
            if target.exists():raise FileExistsError('Preserve prior package or choose new output before replacing: '+str(target))
            z=zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True)
        before=p.stat()
        entry={'path':str(p.relative_to(ROOT)),'bytes':before.st_size,'sha256':sha(p)}
        z.write(p,arcname=entry['path'])
        after=p.stat()
        if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns:
            raise RuntimeError('Input changed while packaging: '+str(p))
        members.append(entry)
        if z.fp.tell()>=MAX_COMPRESSED:close_part()
    if z is not None:close_part()
    return reports

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--inventory-only',action='store_true');ap.add_argument('--group',choices=['all','replay_core','source_evidence','review_evidence'],default='all');a=ap.parse_args()
    groups=inventory()
    counts={k:{'files':len(v),'uncompressed_bytes':sum(p.stat().st_size for p in v)}for k,v in groups.items()}
    print(json.dumps({'inventory':counts},ensure_ascii=False),flush=True)
    if a.inventory_only:return
    prog,run=check_complete()
    PACKAGES.mkdir(exist_ok=True)
    started=time.time();reports=[]
    for k,paths in groups.items():
        if a.group!='all' and k!=a.group:continue
        reports+=write_group(k,paths)
    receipt={'group_selection':a.group,'packages':reports,'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'python':platform.python_version(),'elapsed_seconds':time.time()-started,'input_inventory':counts,'primary_review_windows':prog['completed_games'],'full_collection_finished':True,'strict_new_exact_day7_day60_labels':0,'complete_market_claim':False,'replay_core_scope':'Core model replay from frozen comment corpus, targets and scripts. Full source QA requires the source and review evidence parts too.'}
    (PACKAGES/f'package_receipt_{a.group}.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
    print(json.dumps({'receipt':str(PACKAGES/f'package_receipt_{a.group}.json'),'packages':len(reports),'elapsed_seconds':round(time.time()-started,1)},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
