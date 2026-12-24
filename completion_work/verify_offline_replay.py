#!/usr/bin/env python3
"""Extract delivered replay ZIPs and reproduce the analysis without network IO."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
import pandas as pd

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb')as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--packages',type=Path,default=HERE/'deliverables/packages')
    ap.add_argument('--workdir',type=Path,default=HERE/'.offline-replay')
    ap.add_argument('--resume',action='store_true')
    a=ap.parse_args();started=time.time()
    archives=sorted(a.packages.glob('steam_research_replay_core_*_20261209.zip'))
    if not archives:raise FileNotFoundError('No final replay package found')
    marker=a.workdir/'.this_is_a_research_replay_copy'
    if a.workdir.exists() and not (a.resume and marker.exists()):raise FileExistsError(a.workdir)
    a.workdir.mkdir(parents=True,exist_ok=True);marker.write_text('Created by verify_offline_replay.py; reproducible transient copy.\n')
    verified=0
    for archive in archives:
        with zipfile.ZipFile(archive)as z:
            manifest_names=[x for x in z.namelist() if x.startswith('PACKAGE_PART_MANIFEST_replay_core_')]
            if len(manifest_names)!=1:raise ValueError('Expected one package-part manifest')
            manifest=json.loads(z.read(manifest_names[0]))
            for item in z.infolist():
                rel=Path(item.filename)
                if rel.is_absolute() or '..'in rel.parts:raise ValueError('Unsafe archive member')
            z.extractall(a.workdir)
            for item in manifest['files']:
                path=a.workdir/item['path']
                if path.stat().st_size!=item['bytes'] or sha(path)!=item['sha256']:raise ValueError('Package hash mismatch: '+item['path'])
                verified+=1
    print(f'Extracted and SHA-256 checked {verified} files from {len(archives)} replay archive(s)',flush=True)
    # Remove only derived outputs inside this explicitly marked disposable copy.
    # Otherwise an old delivered output could survive a failed/missing rebuild
    # and incorrectly be compared as though the replay had generated it.
    copied_analysis=a.workdir/'completion_work/analysis'
    removed_outputs=[]
    for name in ['outputs','actual_income','actual_income_current_snapshot','external_net_sales']:
        generated=copied_analysis/name
        if generated.exists():
            if not marker.exists() or generated.is_symlink() or generated.parent.resolve()!=copied_analysis.resolve():
                raise RuntimeError('Refusing to clear an unmarked or redirected replay path')
            shutil.rmtree(generated)
        removed_outputs.append(str(generated.relative_to(a.workdir)))
    guard=a.workdir/'.offline-network-guard';guard.mkdir(exist_ok=True)
    guard_code='''import socket
_original_connect=socket.socket.connect
_original_connect_ex=socket.socket.connect_ex
def _offline_connect(self,address):
    if self.family in (socket.AF_INET,socket.AF_INET6):
        raise RuntimeError("Internet access is disabled for the packaged research replay")
    return _original_connect(self,address)
def _offline_connect_ex(self,address):
    if self.family in (socket.AF_INET,socket.AF_INET6):
        raise RuntimeError("Internet access is disabled for the packaged research replay")
    return _original_connect_ex(self,address)
socket.socket.connect=_offline_connect
socket.socket.connect_ex=_offline_connect_ex
'''
    (guard/'sitecustomize.py').write_text(guard_code)
    env=os.environ.copy()
    env.update({'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','MPLBACKEND':'Agg'})
    env['PYTHONPATH']=str(guard.resolve())+(os.pathsep+env['PYTHONPATH']if env.get('PYTHONPATH')else'')
    commands=[
        ['completion_work/analysis/run_interval_research.py'],
        ['completion_work/analysis/run_actual_income_exploration.py'],
        ['completion_work/analysis/run_actual_income_current_snapshot.py','--reviews','completion_work/reviews/actual_supplement','--extra-targets','completion_work/qa/911_operator_actual_income_addition.csv'],
        ['completion_work/analysis/run_provider_sensitivity.py'],
        ['completion_work/analysis/run_external_net_cases.py'],
        ['completion_work/analysis/run_early_paid_replacement.py'],
    ]
    executed=[]
    for i,command in enumerate(commands,1):
        start=time.time();print('Replaying '+command[0],flush=True)
        log=a.workdir/f'replay_command_{i:02d}.log'
        with log.open('w')as out:
            result=subprocess.run([sys.executable,*command],cwd=a.workdir,env=env,stdout=out,stderr=subprocess.STDOUT,check=False)
        executed.append({'command':command,'returncode':result.returncode,'elapsed_seconds':round(time.time()-start,3)})
        if result.returncode:
            print(log.read_text()[-10000:],flush=True)
            raise RuntimeError('Offline replay command failed: '+command[0])
    expected=HERE/'analysis';actual=a.workdir/'completion_work/analysis'
    csvs=sorted((expected/'outputs').glob('*/model_metrics.csv'))+sorted((expected/'outputs').glob('*/test_game_predictions.csv'))
    csvs+=sorted((expected/'actual_income').glob('*_predictions.csv'))
    csvs+=sorted((expected/'actual_income_current_snapshot').glob('*_predictions.csv'))
    csvs+=[expected/'external_net_sales/case_predictions.csv',expected/'external_net_sales/paired_case_error_bounds.csv',expected/'external_net_sales/case_summary.csv']
    checked=[]
    for source in csvs:
        rel=source.relative_to(expected);replay=actual/rel
        left=pd.read_csv(source);right=pd.read_csv(replay)
        pd.testing.assert_frame_equal(left,right,check_exact=False,rtol=1e-9,atol=1e-10)
        checked.append({'path':str(Path('completion_work/analysis')/rel),'rows':len(left),'columns':len(left.columns),'source_sha256':sha(source),'replayed_sha256':sha(replay),'byte_identical':sha(source)==sha(replay)})
    paired=[]
    for source in sorted((expected/'outputs').glob('*/paired_comparisons.json')):
        replay=actual/source.relative_to(expected)
        left=pd.DataFrame(json.loads(source.read_text()));right=pd.DataFrame(json.loads(replay.read_text()))
        # Lists of bootstrap endpoints must match exactly in this same runtime;
        # ordinary float columns retain the numerical tolerance above.
        pd.testing.assert_frame_equal(left,right,check_exact=False,rtol=1e-9,atol=1e-10)
        paired.append(str(source.relative_to(HERE)))
    summary_checks=[]
    for name in ['actual_income','actual_income_current_snapshot']:
        source=expected/name/'summary.json';replay=actual/name/'summary.json'
        left=json.loads(source.read_text());right=json.loads(replay.read_text())
        pd.testing.assert_frame_equal(pd.DataFrame(left['models']),pd.DataFrame(right['models']),check_exact=False,rtol=1e-9,atol=1e-10)
        summary_checks.append({'path':str(source.relative_to(HERE)),'model_rows':len(left['models']),'fields_checked':list(left['models'][0]),'source_sha256':sha(source),'replayed_sha256':sha(replay)})
    result={'status':'PASS','network_called_by_replay_scripts':False,'python_AF_INET_AF_INET6_connect_disabled':True,'offline_guard_sha256':sha(guard/'sitecustomize.py'),'replay_scope':'Core model scripts from the extracted delivery packages; source-response audits are separate.','delivered_derived_output_directories_removed_before_execution':removed_outputs,'archives':[{'filename':p.name,'bytes':p.stat().st_size,'sha256':sha(p)}for p in archives],'input_files_verified':verified,'commands':executed,'csv_outputs_compared':checked,'paired_comparison_jsons_checked':paired,'income_model_summary_checks':summary_checks,'all_compared_numerical_outputs_equal_at_rtol1e_9_atol1e_10':True,'byte_identical_csv_outputs':sum(x['byte_identical']for x in checked),'csv_outputs_total':len(checked),'elapsed_seconds':round(time.time()-started,3),'python':sys.version,'thread_settings':{k:env[k]for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']},'workdir':str(a.workdir)}
    dest=HERE/'qa/offline_replay_qa.json';dest.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps({'status':result['status'],'input_files_verified':verified,'csv_outputs':len(checked),'paired_comparison_jsons':len(paired),'byte_identical_csv_outputs':result['byte_identical_csv_outputs'],'elapsed_seconds':result['elapsed_seconds'],'receipt':str(dest)},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
