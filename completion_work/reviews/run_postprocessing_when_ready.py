#!/usr/bin/env python3
"""Finish all authorized supplement, verification and export steps sequentially."""
import argparse,datetime as dt,fcntl,json,subprocess,sys,time
from pathlib import Path
OUT=Path(__file__).resolve().parent;ROOT=OUT.parent.parent
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def atomic(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resume-from');args=parser.parse_args()
    execution_lock=(OUT/'postprocessing_execution.lock').open('a+')
    try:fcntl.flock(execution_lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('Another postprocessing watcher already owns the execution lock')
    while True:
        path=OUT/'completion.json'
        if path.exists():
            data=json.loads(path.read_text())
            if data.get('queue_finished') and data.get('completed_games',0)>=14929:break
        if (OUT/'STOP_POSTPROCESSING').exists():raise SystemExit('Postprocessing stopped before new work')
        time.sleep(10)
    steps=[
        ('ea_supplement','collect_ea_correction_supplement.py',['--execute']),
        ('interrupted_transport_repair','repair_interrupted_transport.py',[]),
        ('summary_retry','repair_failed_counts.py',[]),
        ('negative_index_gaps','verify_index_gaps.py',['--execute']),
        ('primary_gap_raw_evidence_qa','audit_gap_raw_coverage.py',[]),
        ('primary_final_exports','finalize_review_exports.py',[]),
        ('primary_independent_qa','audit_full_reviews.py',[]),
        ('final_playtime_window_diagnostic','export_playtime_window_diagnostic.py',[]),
        ('actual_income_supplement','collect_actual_supplement.py',['--execute']),
        ('provider_anchor_supplement','collect_provider_supplement.py',['--execute']),
        ('verified_early_paid_supplement','collect_verified_early_paid_supplement.py',['--execute']),
        ('supplement_gap_raw_evidence_qa','audit_gap_raw_coverage.py',['--directories','actual_supplement','provider_supplement','external_net_supplement','verified_early_paid_supplement']),
        ('supplement_independent_qa','audit_supplements.py',['--directories','actual_supplement','provider_supplement','external_net_supplement','verified_early_paid_supplement']),
        ('final_collection_manifest','finalize_collection_manifest.py',[]),
    ]
    previous=[]
    if args.resume_from:
        names=[s[0] for s in steps]
        if args.resume_from not in names:raise ValueError('Unknown resume step')
        index=names.index(args.resume_from);previous=names[:index]
        saved=json.loads((OUT/'postprocessing_progress.json').read_text())
        if not set(previous).issubset(saved.get('completed_steps',[])):raise RuntimeError('Cannot skip postprocessing steps that have not previously succeeded')
        steps=steps[index:]
    progress={'started_at_utc':now(),'status':'running','completed_steps':previous,'resumed_from_step':args.resume_from};atomic(OUT/'postprocessing_progress.json',progress)
    for name,script,args in steps:
        progress['active_step']=name;progress['updated_at_utc']=now();atomic(OUT/'postprocessing_progress.json',progress)
        log=OUT/f'{name}.log';command=[sys.executable,str(OUT/script),*args]
        with log.open('w') as stream:
            child=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
            while child.poll() is None:
                if (OUT/'STOP_POSTPROCESSING').exists():child.terminate();child.wait();raise SystemExit('Stopped current postprocessing child')
                time.sleep(1)
        if child.returncode!=0:
            progress.update({'status':'failed','failed_step':name,'return_code':child.returncode,'log':str(log),'updated_at_utc':now()});atomic(OUT/'postprocessing_progress.json',progress)
            raise SystemExit(f'{name} failed; see {log}')
        progress['completed_steps'].append(name);progress['updated_at_utc']=now();atomic(OUT/'postprocessing_progress.json',progress)
        if name=='primary_independent_qa':
            atomic(OUT/'primary_frame_ready.json',{'ready_at_utc':now(),'full_primary_export_complete':True,'independent_qa_passed':True,
                   'final_data_summary':'final_data_summary.json','firstweek_counts':'firstweek_counts.csv','negative_features':'negative_game_features.csv','negative_reviews':'negative_reviews_all_languages.jsonl'})
    progress.update({'status':'complete','active_step':None,'finished_at_utc':now()});atomic(OUT/'postprocessing_progress.json',progress)
    atomic(OUT/'all_review_collection_finished.json',{'finished_at_utc':now(),'primary_summary':json.loads((OUT/'final_data_summary.json').read_text()),
           'actual_supplement':json.loads((OUT/'actual_supplement/completion.json').read_text()),
           'provider_supplement':json.loads((OUT/'provider_supplement/completion.json').read_text()),
           'external_net_supplement':json.loads((OUT/'external_net_supplement/completion.json').read_text()),
           'verified_early_paid_supplement':json.loads((OUT/'verified_early_paid_supplement/completion.json').read_text()),
           'final_delivery_manifest':'collection_delivery_manifest.json',
           'primary_qa_pass':json.loads((OUT/'independent_recompute_qa.json').read_text())['pass'],
           'actual_qa_pass':json.loads((OUT/'actual_supplement/independent_recompute_qa.json').read_text())['pass'],
           'provider_qa_pass':json.loads((OUT/'provider_supplement/independent_recompute_qa.json').read_text())['pass'],
           'external_net_qa_pass':json.loads((OUT/'external_net_supplement/independent_recompute_qa.json').read_text())['pass'],
           'verified_early_paid_qa_pass':json.loads((OUT/'verified_early_paid_supplement/independent_recompute_qa.json').read_text())['pass']})
    print(json.dumps(progress),flush=True)
if __name__=='__main__':main()
