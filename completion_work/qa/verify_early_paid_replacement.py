"""Direct raw-row, endpoints and no-duplication QA; never model/test outputs."""
from pathlib import Path
import bisect,collections,csv,datetime as dt,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'completion_work/targets/ea_playtime_diagnostic'
RAW=ROOT/'fullscale_work/new_history/nicokuo'
sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
import pyarrow.parquet as pq
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
states=rows(OUT/'verified_early_paid_all_date_target_states.csv')
queue=rows(OUT/'verified_early_paid_review_windows.csv')
targets=rows(OUT/'verified_early_paid_replacement_targets.csv')
audit=rows(OUT/'all33_anchor_dispositions.csv')
errors=[];references={};nrefs=0
curves=collections.defaultdict(list)
for r in pq.read_table(ROOT/'fullscale_work/new_history/outputs/nicokuo_monthly_observations.parquet',filters=[('app_id','in',[r['app_id'] for r in states])]).to_pylist():
 try:v=int(r['cumulative_copies_estimate'])
 except (TypeError,ValueError):continue
 curves[r['app_id']].append((dt.datetime.fromisoformat(r['observed_at_naive']),v))
for seq in curves.values():seq.sort()
for r in states:
 start=dt.datetime.fromisoformat(r['scenario_anchor_date']).replace(tzinfo=dt.timezone.utc)
 if int(r['window_start'])!=int(start.timestamp()) or int(r['window_end'])!=int(start.timestamp())+604799:errors.append(['bad_week',r['app_id']])
 if dt.datetime.fromisoformat(r['forecast_time_utc']).timestamp()!=int(r['window_end'])+1:errors.append(['bad_forecast',r['app_id']])
 seq=curves[r['app_id']];times=[t for t,v in seq]
 for endpoint,off in [('d7',6),('d60',59)]:
  day=(start+dt.timedelta(days=off)).replace(tzinfo=None)
  if r['day7_date' if endpoint=='d7' else 'day60_date']!=day.date().isoformat():errors.append(['bad_calendar',r['app_id'],endpoint])
  for side in ['left','right']:
   pre=f'{endpoint}_{side}';tim=r[pre+'_timestamp']
   i=bisect.bisect_left(times,day)-1 if side=='left' else bisect.bisect_left(times,day+dt.timedelta(days=1))
   expected=seq[i] if 0<=i<len(seq) else None
   if (not tim)!=(expected is None):errors.append(['missing_or_extra_endpoint',r['app_id'],pre])
   if not tim:continue
   if (dt.datetime.fromisoformat(tim),int(r[pre+'_sales_estimate']))!=expected:errors.append(['not_nearest_outer_guard',r['app_id'],pre])
   key=(r[pre+'_source_file'],int(r[pre+'_source_row']))
   val=(r['app_id'],tim,float(r[pre+'_sales_estimate']))
   if key in references and references[key]!=val:errors.append(['conflicting_raw_ref',key])
   references[key]=val;nrefs+=1
 if r['conditional_target_available']=='True':
  low=max(0,int(r['d60_left_sales_estimate'])-int(r['d7_right_sales_estimate']))
  high=int(r['d60_right_sales_estimate'])-int(r['d7_left_sales_estimate'])
  if (int(r['target_lower']),int(r['target_upper']))!=(low,high) or not 0<=low<=high:errors.append(['bad_interval_arithmetic',r['app_id']])
  maximum=max(dt.datetime.fromisoformat(r[k]) for k in ['d7_right_timestamp','d60_right_timestamp']).replace(tzinfo=dt.timezone.utc)
  if dt.datetime.fromisoformat(r['label_bracket_available_time'])!=maximum:errors.append(['bad_label_availability',r['app_id']])
  lo,hi=dt.datetime.fromisoformat(r['d7_left_timestamp']),dt.datetime.fromisoformat(r['d60_right_timestamp'])
  vals=[v for t,v in seq if lo<=t<=hi]
  if any(b<a for a,b in zip(vals,vals[1:])):errors.append(['observed_decline',r['app_id']])
seen=set()
for f in {k[0] for k in references}:
 for n,r in enumerate(rows(RAW/f),2):
  key=(f,n)
  if key in references:
   got=(r['steamId'],r['firstTimeStamp'],float(r['firstSales']))
   if got!=references[key]:errors.append(['raw_source_mismatch',key])
   seen.add(key)
if len(seen)!=len(references):errors.append(['unresolved_raw_rows'])
if queue!=targets:errors.append(['queue_target_mismatch'])
if len(queue)!=len({r['app_id'] for r in queue}) or len(queue)!=len({r['window_id'] for r in queue}):errors.append(['duplicate_new_window'])
remove={r['app_id'] for r in audit if r['verified_reanchor_required']=='True'}
for r in queue:
 if r['app_id'] not in remove or r['conditional_target_available']!='True' or r['continuous_public_paid_access']!='True':errors.append(['invalid_new_member',r['app_id']])
 if r['strict_original_training_ready']!='False' or r['first_paid_launch_verified']!='False' or r['independent_actual_sales']!='False':errors.append(['unjustified_truth_upgrade',r['app_id']])
 if r['window_protocol_id']!='verified_early_paid_calendar_day1_to_day7_v1':errors.append(['bad_protocol',r['app_id']])
evidence_files=set();gidchecks=0
for r in audit:
 blobs=[]
 for e in json.loads(r['anchor_evidence_receipts_json']):
  p=ROOT/e['path'];evidence_files.add(p)
  if not p.exists() or sha(p)!=e['sha256']:errors.append(['evidence_hash_mismatch',r['app_id'],e['path']])
  elif p.suffix=='.json':blobs.append(p.read_text())
 for gid in r['anchor_news_gids'].split('|'):
  if gid:
   gidchecks+=1
   if not any(gid in b for b in blobs):errors.append(['news_gid_not_in_registered_raw_evidence',r['app_id'],gid])
main=ROOT/'completion_work/targets/all_history_game_targets.csv';mainsha=sha(main)
if mainsha!='534ad55b0773ef89507a560b96c16c60f0be4ce9c1ffa0f5f959f811a89b7f29':errors.append(['frozen_main_changed'])
mainids={r['app_id'] for r in rows(main) if r['auxiliary_interval_analysis_candidate']=='True'}
newids={r['app_id'] for r in queue}
combined=(mainids-remove)|newids
result={'status':'PASS' if not errors else 'FAIL','checked_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
 'all_disposition_games':len(audit),'date_target_states':len(states),'new_windows':len(queue),
 'endpoint_references_checked':nrefs,'distinct_raw_rows_verified':len(seen),'evidence_files_hashed':len(evidence_files),
 'primary_news_identifiers_found_in_raw_source':gidchecks,'all_nearest_outer_calendar_brackets_checked':True,
 'right_bracket_label_availability_checked':True,'new_window_duplicate_appids':len(queue)-len(newids),
 'main_eligible_before_feature_completeness':len(mainids),'old_main_eligible_removed':len(mainids&remove),
 'new_valid_target_replacements':len(mainids&newids),'new_target_additions':len(newids-mainids),
 'combined_target_eligible_before_feature_completeness':len(combined),'main_sha256_preserved':mainsha,
 'review_queue_sha256':sha(OUT/'verified_early_paid_review_windows.csv'),'read_final_model_outputs':False,
 'read_final_third_batch_pain_labels':False,'errors':errors}
(OUT/'provenance_qa.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=2));assert not errors
