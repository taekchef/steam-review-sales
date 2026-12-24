#!/usr/bin/env python3
"""Offline, resumable orchestration of the frozen public-data analysis plan.

Only a stage whose final collection/QA marker and dependencies exist can run.
--check-only writes a readiness plan without fitting any model. --watch resumes
ready stages as separate exports finish; it never initiates source collection.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORK=ROOT/'completion_work'
THREADS={'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
DEPENDENT_CODE={
    'main_interval':['interval_model.py','pain_features.py','pain_corpus.py','input_checks.py','pain_features_v2_1_frozen.py'],
    'legacy_income':['interval_model.py'],
    'current_income':['interval_model.py','pain_features.py','pain_corpus.py','input_checks.py'],
    'provider_sensitivity':['run_interval_research.py','interval_model.py','pain_features.py','pain_corpus.py','input_checks.py'],
    'external_net_cases':['run_interval_research.py','interval_model.py','pain_features.py','pain_corpus.py','input_checks.py'],
    'continuous_paid_replacement':['run_interval_research.py','interval_model.py','pain_features.py','pain_corpus.py','input_checks.py'],
    'figures_and_report':[]}


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    temporary.replace(path)


def stage_plan(output_root):
    output=output_root/'outputs';income=output_root/'actual_income';current=output_root/'actual_income_current_snapshot';external=output_root/'external_net_sales'
    review=WORK/'reviews';target=WORK/'targets'
    def command(script,*args):return [sys.executable,str(HERE/script),*map(str,args)]
    def review_inputs(directory,primary=False):
        return [directory/('primary_frame_ready.json'if primary else 'final_export_ready.json'),directory/'firstweek_counts.csv',directory/'negative_game_features.csv',directory/'negative_reviews_all_languages.jsonl']
    return [
        {'name':'main_interval','dependencies':[],'command':command('run_interval_research.py','--output',output),'markers':[review/'primary_frame_ready.json'],'inputs':lambda:review_inputs(review,True)+[target/'all_history_game_targets.csv',review/'progress.json',HERE/'pain_blind_sample.csv',HERE/'pain_validation_blind_sample.csv',HERE/'pain_final_blind_sample.csv'],'outputs':[output/'run_manifest.json',output/'interval_analysis_panel.csv',output/'all_experiment_summaries.json']},
        {'name':'legacy_income','dependencies':['main_interval'],'command':command('run_actual_income_exploration.py','--source',WORK/'legacy_recovered/income15.csv','--output',income),'markers':[],'inputs':lambda:[WORK/'legacy_recovered/income15.csv'],'outputs':[income/'summary.json',income/'complete9_predictions.csv',income/'near_complete_verified11_predictions.csv',income/'broader12_earlier_alpha_conflict_predictions.csv']},
        {'name':'current_income','dependencies':['main_interval'],'command':command('run_actual_income_current_snapshot.py','--reviews',review/'actual_supplement','--extra-targets',WORK/'qa/911_operator_actual_income_addition.csv','--output',current),'markers':[review/'actual_supplement/final_export_ready.json'],'inputs':lambda:review_inputs(review/'actual_supplement')+[WORK/'legacy_recovered/income15.csv',WORK/'qa/911_operator_actual_income_addition.csv'],'outputs':[current/'summary.json',current/'current_verified_basegame_complete_predictions.csv']},
        {'name':'provider_sensitivity','dependencies':['main_interval'],'command':command('run_provider_sensitivity.py','--main-output',output),'markers':[review/'provider_supplement/final_export_ready.json'],'inputs':lambda:review_inputs(review/'provider_supplement')+[target/f'provider_anchor_supplement/provider_{s}_targets_analysis.csv'for s in ['center','earliest','latest']]+[output/'interval_analysis_panel.csv',output/'frozen_calendar_cuts.json'],'outputs':[output/'provider_added_inputs/provider_addition_summary.json',*[output/f'provider_added_{s}/experiment_summary.json'for s in ['center','earliest','latest']]]},
        {'name':'external_net_cases','dependencies':['main_interval'],'command':command('run_external_net_cases.py','--main-output',output,'--output',external),'markers':[review/'external_net_supplement/final_export_ready.json'],'inputs':lambda:review_inputs(review/'external_net_supplement')+[WORK/'qa/external_net_sales_cases.csv',output/'interval_analysis_panel.csv'],'outputs':[external/'summary.json',external/'case_predictions.csv',external/'paired_case_error_bounds.csv']},
        {'name':'continuous_paid_replacement','dependencies':['main_interval'],'command':command('run_early_paid_replacement.py','--main-output',output),'markers':[review/'verified_early_paid_supplement/final_export_ready.json'],'inputs':lambda:review_inputs(review/'verified_early_paid_supplement')+[target/'ea_playtime_diagnostic/all33_anchor_dispositions.csv',target/'ea_playtime_diagnostic/verified_early_paid_replacement_targets.csv',output/'interval_analysis_panel.csv',output/'frozen_calendar_cuts.json'],'outputs':[output/'early_paid_replacement_inputs/replacement_summary.json',output/'verified_early_paid_anchor_replacement/experiment_summary.json']},
        {'name':'figures_and_report','dependencies':['main_interval','legacy_income','current_income','provider_sensitivity','external_net_cases','continuous_paid_replacement'],'command':command('render_results.py','--analysis-output-root',output_root),'markers':[],'inputs':lambda:[output/'all_experiment_summaries.json',output/'cohort_summary.json',output/'main_all_widths_complete/experiment_summary.json',output/'main_all_widths_complete/model_metrics.csv',output/'main_all_widths_complete/paired_comparisons.json',output/'annotation_game_split_summary.json',income/'summary.json',current/'summary.json',current/'current_verified_basegame_complete_predictions.csv',external/'summary.json',external/'case_predictions.csv',external/'paired_case_error_bounds.csv',output/'early_paid_replacement_inputs/replacement_summary.json',HERE/'pain_final_validation_audit.json',*sorted(output.glob('*/paired_comparisons.json'))],'outputs':[output_root/'RESEARCH_RESULTS_ZH.md',*[output_root/'figures'/f'{name}.{extension}'for name in ['interval_model_comparison','interval_sensitivity_comparison','identified_error_bounds','actual_income_predictions']for extension in ['png','svg']]]}
    ]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-root',type=Path,default=HERE,help='Alternative root permits an independent replay without overwriting delivered results.')
    parser.add_argument('--check-only',action='store_true',help='Write readiness/checkpoint plan; do not execute models.')
    parser.add_argument('--watch',action='store_true',help='Wait in 30-second increments for final export markers and resume ready stages.')
    parser.add_argument('--force',action='store_true',help='Recompute every stage once, ignoring earlier matching checkpoints.')
    a=parser.parse_args();a.output_root=a.output_root.resolve();a.output_root.mkdir(parents=True,exist_ok=True)
    stages=stage_plan(a.output_root);checkpoint_path=a.output_root/'orchestration_checkpoint.json'
    checkpoints=json.loads(checkpoint_path.read_text())if checkpoint_path.exists()else {'stages':{}}
    checkpoints.update({'plan_version':'frozen_public_data_completion_v1','output_root':str(a.output_root),'thread_environment':THREADS,'no_network_collection_performed_by_orchestrator':True,'updated_at_utc':now()})
    if a.check_only:
        ready=[]
        for stage in stages:
            missing=[str(path)for path in stage['markers']if not path.is_file()]
            ready.append({'stage':stage['name'],'command':stage['command'],'dependencies':stage['dependencies'],'final_export_markers_ready':not missing,'missing_markers':missing,'expected_outputs':[str(path)for path in stage['outputs']]})
        plan={'checked_at_utc':now(),'models_executed':False,'thread_environment':THREADS,'stages':ready,'all_collection_markers_ready':all(r['final_export_markers_ready']for r in ready)}
        write_json(a.output_root/'orchestration_readiness.json',plan)
        print(json.dumps(plan,ensure_ascii=False,indent=2))
        return 0 if plan['all_collection_markers_ready']else 2
    env=os.environ.copy();env.update(THREADS)
    runtime={'python':platform.python_version()}
    for package in ['numpy','pandas','scipy','scikit-learn','matplotlib']:
        try:runtime[package]=version(package)
        except PackageNotFoundError:runtime[package]='not_installed'
    checkpoints['runtime_versions']=runtime
    logdir=a.output_root/'orchestration_logs';logdir.mkdir(exist_ok=True)
    hashes={};executed=set();last_waiting=None
    def fingerprint(path):
        path=Path(path);stat=path.stat();key=(str(path),stat.st_size,stat.st_mtime_ns)
        if key not in hashes:
            digest=hashlib.sha256()
            with path.open('rb')as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
            hashes[key]=digest.hexdigest()
        return hashes[key]
    while True:
        waiting=[];validated_current=set()
        for stage in stages:
            name=stage['name'];records=checkpoints['stages']
            dependencies_ok=all(dep in validated_current for dep in stage['dependencies'])
            inputs=stage['inputs']()
            missing=[str(path)for path in stage['markers']+inputs if not path.is_file()]
            if missing or not dependencies_ok:
                waiting.append(name)
                if records.get(name,{}).get('status')!='completed':
                    records[name]={'status':'waiting_for_final_exports_or_dependencies','missing_files':sorted(set(missing)),'dependencies':stage['dependencies']}
                continue
            code_files=[Path(stage['command'][1]),HERE/'requirements.txt']+[HERE/name for name in DEPENDENT_CODE[stage['name']]]
            all_inputs=sorted(set(inputs+code_files),key=str)
            input_hashes={str(path):fingerprint(path)for path in all_inputs}
            signature_data={'command':stage['command'],'input_sha256':input_hashes,'dependency_signatures':{dep:records[dep]['signature']for dep in stage['dependencies']},'thread_environment':THREADS,'runtime_versions':runtime}
            signature=hashlib.sha256(json.dumps(signature_data,sort_keys=True).encode()).hexdigest()
            prior=records.get(name,{})
            valid_prior=prior.get('status')=='completed'and prior.get('signature')==signature and all(path.is_file()for path in stage['outputs'])
            if valid_prior and (not a.force or name in executed):
                validated_current.add(name)
                continue
            log=logdir/(name+'.log');start=time.perf_counter()
            records[name]={'status':'running','started_at_utc':now(),'signature':signature,'command':stage['command'],'input_sha256':input_hashes,'log_file':str(log),'expected_outputs':[str(path)for path in stage['outputs']]}
            checkpoints['status']='running';checkpoints['updated_at_utc']=now();write_json(checkpoint_path,checkpoints)
            print('[running] '+name,flush=True)
            with log.open('w')as f:
                result=subprocess.run(stage['command'],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
            records[name].update({'returncode':result.returncode,'finished_at_utc':now(),'elapsed_seconds':time.perf_counter()-start})
            if result.returncode or not all(path.is_file()for path in stage['outputs']):
                records[name]['status']='failed';checkpoints['status']='failed';write_json(checkpoint_path,checkpoints)
                print('[failed] '+name+'; inspect '+str(log),flush=True)
                return result.returncode or 1
            records[name]['status']='completed';executed.add(name);validated_current.add(name);write_json(checkpoint_path,checkpoints)
            print('[completed] '+name,flush=True)
        complete=len(validated_current)==len(stages)
        checkpoints['status']='completed'if complete else 'waiting_for_final_exports_or_dependencies'
        checkpoints['waiting_stages']=waiting;checkpoints['validated_current_stages']=sorted(validated_current)
        checkpoints['updated_at_utc']=now();write_json(checkpoint_path,checkpoints)
        if complete:
            print('[completed] all frozen analysis stages',flush=True)
            return 0
        if waiting!=last_waiting:
            print('[waiting] '+', '.join(waiting),flush=True);last_waiting=waiting
        if not a.watch:return 2
        time.sleep(30)


if __name__=='__main__':
    raise SystemExit(main())
