#!/usr/bin/env python3
"""Conservatively tighten already-recorded coverage flags using raw page validity.

No network. Never promotes a coverage/completeness flag from false to true.
Original pre-reconciliation states and reports are preserved. Independent raw
recomputation is a separate subsequent program and may still fail this output.
"""
import argparse, datetime as dt, json, shutil
from pathlib import Path
BASE=Path(__file__).resolve().parent;ROOT=BASE.parent.parent
METHOD='cached_negative_ids_plus_segment_indices_then_targeted_all_sentiment'
def integer(x):return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def atomic(path,value):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def run(name):
    out=BASE if name=='primary' else BASE/name
    backup=out/'game_state_before_coverage_rule_reconciliation';reports_backup=out/'gap_verification_before_coverage_rule_reconciliation'
    backup.mkdir(exist_ok=True);reports_backup.mkdir(exist_ok=True);changes=[];results=[];seen=0
    for path in sorted((out/'game_state').glob('*.json')):
        state=json.loads(path.read_text());v=state.get('all_sentiment_gap_verification')
        if not v or v.get('verification_method')!=METHOD:continue
        seen+=1;altered=[];old_negative=state['summary']['negative_retrieval_complete']
        if not (backup/path.name).exists():shutil.copyfile(path,backup/path.name)
        original_saved=json.loads((backup/path.name).read_text());original_flags={p['partition_index']:p['negative_coverage_verified'] for p in original_saved['all_sentiment_gap_verification']['partitions']}
        for part in v['partitions']:
            pages=[p for p in state['pages'] if p.get('page_kind')=='all_gap_verification' and p.get('verification_partition_index')==part['partition_index']]
            known=[];valid=True
            for page in pages:
                receipt=json.loads((ROOT/page['receipt_file']).read_text());data=(receipt.get('response') or {}).get('response') or {}
                n=integer(data.get('total_matching'));reviews=data.get('reviews');qs=data.get('query_summary') or {}
                if n is not None:known.append(n)
                explicit_zero=n==0 and reviews is None and all(integer(qs.get(k))==0 for k in ['total_reviews','total_positive','total_negative'])
                valid=valid and receipt.get('http_status')==200 and (isinstance(reviews,list) or explicit_zero)
            index=known[0] if known and len(set(known))==1 else None
            indices_valid=len(known)==len(pages) and index is not None and index==part['first_summary']['total']
            old=part['negative_coverage_verified']
            part['negative_coverage_verified']=bool(old and valid and indices_valid)
            part['complete']=bool(part['complete'] and valid and indices_valid)
            part['all_fetched_pages_transport_and_structure_valid']=bool(valid)
            part['all_page_indices_explicit_stable_match_first_total']=bool(indices_valid)
            if old!=part['negative_coverage_verified']:altered.append(part['partition_index'])
        old_global=v['negative_coverage_complete_after_partition_checks']
        v['negative_coverage_complete_after_partition_checks']=bool(old_global and v['all_three_partition_indices_match_original_whole'] and all(p['negative_coverage_verified'] for p in v['partitions']) and not v['cross_partition_duplicate_ids'])
        v['all_sentiment_complete']=bool(v['all_sentiment_complete'] and all(p['complete'] for p in v['partitions']))
        v['coverage_rule_version']='every_observed_page_explicit_stable_index_and_valid_response_v2'
        v['coverage_flags_only_conservatively_tightened']=True
        if old_negative is True and not v['negative_coverage_complete_after_partition_checks']:
            state['summary']['negative_retrieval_complete']=False
            state['summary']['negative_playtime_feature_status']='partial_observed_retrieval'
            state['summary']['pagination_stop_reason']='raw_page_integrity_failed_after_gap_coverage_reconciliation'
        state['summary']['gap_verification_all_index_complete']=v['all_sentiment_complete']
        state['summary']['gap_coverage_rule_version']=v['coverage_rule_version']
        atomic(path,state)
        report_path=out/'gap_verification'/path.name
        if report_path.exists():
            if not (reports_backup/path.name).exists():shutil.copyfile(report_path,reports_backup/path.name)
            report=json.loads(report_path.read_text());report['summary']=v;atomic(report_path,report)
        changes.append({'state_key':path.stem,'app_id':state['counts']['app_id'],'partitions_tightened':altered,
                        'partitions_tightened_from_preserved_original':[p['partition_index'] for p in v['partitions'] if original_flags[p['partition_index']] is True and p['negative_coverage_verified'] is False],
                        'negative_coverage_before':old_global,'negative_coverage_after':v['negative_coverage_complete_after_partition_checks'],
                        'negative_complete_before':old_negative,'negative_complete_before_preserved_original':original_saved['summary']['negative_retrieval_complete'],
                        'negative_complete_after':state['summary']['negative_retrieval_complete']})
    summary_path=out/'gap_verification_summary.json'
    if summary_path.exists():
        old_path=out/'gap_verification_summary_before_coverage_rule_reconciliation.json'
        if not old_path.exists():shutil.copyfile(summary_path,old_path)
        summary=json.loads(summary_path.read_text())
        for path in sorted((out/'game_state').glob('*.json')):
            s=json.loads(path.read_text())
            if s.get('all_sentiment_gap_verification'):results.append(s['all_sentiment_gap_verification'])
        summary['results']=results;summary['coverage_rules_reconciled_without_network']=True;atomic(summary_path,summary)
    result={'frame':name,'completed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'game_windows_checked':seen,
            'partitions_tightened':sum(len(x['partitions_tightened']) for x in changes),
            'negative_complete_claims_tightened':sum(x['negative_complete_before'] is True and x['negative_complete_after'] is False for x in changes),
            'negative_complete_claims_tightened_from_preserved_original':sum(x['negative_complete_before_preserved_original'] is True and x['negative_complete_after'] is False for x in changes),
            'partitions_tightened_from_preserved_original':sum(len(x['partitions_tightened_from_preserved_original']) for x in changes),
            'no_false_to_true_promotion':True,'no_network_requests':True,'changes':changes}
    if not (out/'gap_coverage_rule_reconciliation_initial.json').exists():atomic(out/'gap_coverage_rule_reconciliation_initial.json',result)
    atomic(out/'gap_coverage_rule_reconciliation.json',result);print(json.dumps({k:v for k,v in result.items() if k!='changes'}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--directories',nargs='+',default=['primary']);a=p.parse_args()
    for name in a.directories:run(name)
