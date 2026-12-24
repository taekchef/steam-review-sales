#!/usr/bin/env python3
"""Restore three preexisting, independent disclosure cases without refitting labels."""
import csv, datetime as dt, hashlib, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'completion_work/qa'
SRC=OUT/'external_net_sales_sources'
PROTOCOL='steam_utc_launch_date_calendar_day1_to_day7_v1'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

specs=[
 dict(app_id=3829280,name="The Merchant's Eden",developer_group='Norse Sea Studio',
      launch_date_utc='2026-08-12',target_lower=561,target_upper=561,C7=779,C60=1340,
      source_url='https://www.reddit.com/r/IndieDev/comments/1y6spkf/my_first_steam_game_35_months_in_1500_copies_41/',
      source_image_url='https://i.redd.it/vps68g96l54i1.png',source_publication_date='',source_update_date='',
      source_publication_date_status='not independently recovered from blocked Reddit post',
      source_status='preexisting_Space_locked_nominal_integer_point_reproduced_from_current_primary_PNG',
      source_retrieval_status='primary PNG HTTP 200; Reddit post HTTP 403',
      source_timezone_limit='Sales image omits daily closing timezone; review window uses UTC calendar dates.',
      day_anchor_uncertainty='Nominal launch calendar day1=2026-08-12; no sales-clock sensitivity envelope was supplied with the locked point.',
      target_evidence_type='developer_daily_net_sales_image_nominal_integer_reconstruction',
      target_point_observed=True,exact_transaction_export=False,
      reading_precision_note='Visible bars reproduce 779 and 1340 under saved pixel calibration; 561 remains image-derived, not an audited transaction export.',
      source_refund_definition='Image title/axis explicitly says net copies; refund booking convention unspecified.',
      primary_image_local_path=str((SRC/'tme_daily.png').relative_to(ROOT)),
      primary_image_sha256=sha(SRC/'tme_daily.png'),
      source_lock_page_id='page_170615668d648191918b4b54b52dfabe',
      source_lock_block_id='59f02ac2-cc14-489c-bda3-3309366e39db',
      source_lock_block_hash='b6e2af0eab0929f01e22e0986721f83b18a5c84c8253b8b623fcce4cea5b8850',
      image_digitization_recomputed_this_round=True,
      source_scope_note='Developer chart explicitly identifies The Merchant\'s Eden daily Steam net copies; backend channel/refund timing audit unavailable.'),
 dict(app_id=3751730,name='Loan Shark',developer_group='Studio Ortica',
      launch_date_utc='2025-08-08',target_lower=16987,target_upper=19198,C7='',C60='',
      source_url='https://studioortica.substack.com/p/one-year-and-a-half-of-studio-ortica',
      source_image_url='',source_publication_date='2026-09-30',source_update_date='',
      source_publication_date_status='Page displays 2026-09-30 but text includes as-of 2026-10-26; actual update timestamp unknown.',
      source_status='preexisting_Space_locked_pixel_envelope_inherited_not_redigitized_this_round',
      source_retrieval_status='Developer text retrieved through web search/open; direct HTML HTTP 403; old archive not materialized.',
      source_timezone_limit='Source chart daily closing timezone unspecified; original firstweek prose differs from plotted first seven calendar bars.',
      day_anchor_uncertainty='Locked interval uses chart calendar 2025-08-15 through 2025-10-06; unknown daily clock is a remaining alignment limitation, not proven covered by this pixel envelope.',
      target_evidence_type='developer_daily_net_sales_chart_inherited_reading_envelope',
      target_point_observed=False,exact_transaction_export=False,
      reading_precision_note='16987–19198 is the existing deterministic pixel reading envelope, not a statistical confidence interval. Do not replace it with midpoint or combine article prose C7 with plotted C60.',
      source_refund_definition='Developer reports net Steam copies and excludes consoles/outside-Steam deals; detailed refund posting convention unspecified.',
      primary_image_local_path='',primary_image_sha256='',
      source_lock_page_id='page_170615668d648191918b4b54b52dfabe',
      source_lock_block_id='d38204d1-726a-43c2-91eb-d0c6c417e97c',
      source_lock_block_hash='5a0d39d44cd4d56a7cbf7f472239f93ff6b5c85099fe38ca3f24f8770c321770',
      image_digitization_recomputed_this_round=False,
      source_scope_note='Article explicitly excludes console and outside-Steam deals; locked calendar chart interval takes precedence over prose firstweek 11857.'),
 dict(app_id=1730540,name='Alchemistry',developer_group='Dysnomia',
      launch_date_utc='2022-03-07',target_lower=130,target_upper=230,C7='',C60='',
      source_url='https://blog.dysnomia.studio/blog/en/2023-05-20-alchemistry-figures/',
      source_image_url='https://blog.dysnomia.studio/assets/img/2023-05-20_sold.webp',
      source_publication_date='2023-05-20',source_update_date='2023-12-24',
      source_publication_date_status='Developer blog publication/update dates; raw HTML preserved.',
      source_status='preexisting_Space_and_evidence35_locked_envelope_inherited_primary_image_scope_rechecked',
      source_retrieval_status='Developer blog and source WebP HTTP 200; original digitization script not recovered.',
      source_timezone_limit='Source timezone and start/end-of-day timestamp meaning unspecified; inherited envelope includes ±1 day endpoint alignment.',
      day_anchor_uncertainty='Launch calendar day1=2022-03-07; inherited interval includes ±1 day endpoint alignment plus outer pixel stroke bounds.',
      target_evidence_type='developer_cumulative_net_units_chart_inherited_reading_and_date_envelope',
      target_point_observed=False,exact_transaction_export=False,
      reading_precision_note='130–230 includes prior ±1 day allowance; prior image-only envelope 160–210. Neither is a statistical confidence interval. Diagnostic visual center 182.4 must not be used as a target.',
      source_refund_definition='Green series legend explicitly says Alchemistry (net units); refund posting versus original-sale-date convention unspecified.',
      primary_image_local_path=str((SRC/'alchemistry_net_units.webp').relative_to(ROOT)),
      primary_image_sha256=sha(SRC/'alchemistry_net_units.webp'),
      source_lock_page_id='page_170615668d648191918b4b54b52dfabe',
      source_lock_block_id='98d526e4-d792-4596-871f-805e1c32545e',
      source_lock_block_hash='ee0f04076756caeadd9d998990c7852ee77515c3ac30c7a8026e5b99d4bae3a8',
      image_digitization_recomputed_this_round=False,
      source_scope_note='Steam scope established by developer blog context; cumulative interpretation from levels/shape; same developer as Extortion, so not independent publisher replication from that case.')
]
registry={int(r['appid']):r for r in csv.DictReader((ROOT/'fullscale_work/registry/all_source_appids.csv').open()) if int(r['appid']) in {3829280,3751730,1730540}}
history_ids={int(r['app_id']) for r in csv.DictReader((ROOT/'completion_work/targets/all_history_game_targets.csv').open())}
official_web_refs={3829280:'turn889978154view1',3751730:'turn889978154view2',1730540:'turn889978154view3'}
rows=[]
for spec in specs:
    d=dt.date.fromisoformat(spec['launch_date_utc'])
    start=int(dt.datetime.combine(d,dt.time(0),tzinfo=dt.timezone.utc).timestamp())
    r={**spec,'model_launch_anchor_date':str(d),'window_id':f"externalnet_{spec['app_id']}_{d.strftime('%Y%m%d')}",
       'window_protocol_id':PROTOCOL,'window_start':start,'window_end':start+7*86400-1,
       'review_window_start_date':str(d),'review_window_end_date':str(d+dt.timedelta(days=6)),
       'forecast_time_utc':dt.datetime.fromtimestamp(start+7*86400,dt.timezone.utc).isoformat(),
       'target_period_start_date':str(d+dt.timedelta(days=7)),
       'target_period_end_date':str(d+dt.timedelta(days=59)),
       'target_metric':'independently_disclosed_Steam_net_units_calendar_days8to60',
       'target_definition':'C(day60 end) minus C(day7 end); release calendar date is day1',
       'target_unit':'copies','target_width':spec['target_upper']-spec['target_lower'],
       'target_lower_upper_are_not_confidence_limits':True,'target_values_changed_this_round':False,
       'independent_actual_sales':True,'third_party_estimate_target':False,
       'review_timezone':'UTC','source_sales_timezone_verified_UTC':False,
       'official_store_calendar_date_reverified':True,
       'official_calendar_source_url':f"https://store.steampowered.com/app/{spec['app_id']}/",
       'official_calendar_source_web_ref':official_web_refs[spec['app_id']],
       'calendar_verification_date':'2026-12-09','first_paid_instant_verified':False,
       'release_anchor_scope':'official store release calendar date agrees with inherited locked case; exact first paid instant not established',
       'not_in_15161_history_frame':spec['app_id'] not in history_ids,
       'excluded_from_training':True,'external_case_prediction_only':True,
       'may_infer_average_effect_from_three_cases':False,
       'case_training_rule':'Use source-estimate training labels whose outer right bracketing observation is available before this case forecast time; fixed alpha=1; never add these external targets to training.',
       'estimand_transfer_limit':'Training targets are third-party estimated copies; these outcomes are independently disclosed net copies, so case error measures cross-definition transfer as well as predictive fit.',
       'review_snapshot_limit':'Current surviving firstweek-created reviews, with text/time stable filters, are not point-in-time archived launch snapshots.'}
    assert r['not_in_15161_history_frame'] and registry[spec['app_id']]['in_new_historical_sales_frame']=='False'
    assert registry[spec['app_id']]['gamalytic_firstReleaseDate_utc'][:10]==str(d)
    assert registry[spec['app_id']]['archive_launch_utc'][:10]==str(d)
    rows.append(r)

with (OUT/'external_net_sales_cases.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(OUT/'external_net_sales_cases.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
sources=[]
for p in sorted(SRC.rglob('*')):
    if p.is_file() and p.name!='manifest.json':sources.append({'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p)})
provenance={'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'status':'PASS_restoration_with_explicit_recheck_limits',
 'cases':3,'preexisting_cases_restored':3,'new_independent_sales_targets_discovered':0,
 'nominal_image_point':1,'deterministic_intervals':2,'target_values_changed':0,
 'TME_current_image_nominal_counts_recomputed':json.loads((SRC/'tme_nominal_daily_recheck.json').read_text()),
 'Loan_Shark_interval_inherited_without_original_digitization_replay':True,
 'Alchemistry_interval_inherited_without_original_digitization_replay':True,
 'all_calendar_dates_rechecked_on_official_Steam_store':True,
 'all_outside_15161_training_history_frame':True,'review_API_calls_by_target_agent':0,
 'warnings':['No source daily sales timezone independently verified as UTC.',
             'TME is an image-derived nominal integer point, not a raw transaction export.',
             'Loan Shark prose firstweek and plotted calendar bars differ; no mixed-endpoint subtraction performed.',
             'Loan Shark page publication display and later as-of date differ; update date unknown.',
             'Alchemistry cumulative interpretation and ±1 day/pixel envelope inherited from evidence35 and locked Space audit.',
             'Old ZIP references were readable as metadata in Pages but prepare_materialize rejected the opaque reference arguments; Library title search returned no matching source package. No alternate opaque IDs guessed.',
             'Three external cases are not a training set or a population-average performance test.'],
 'target_table':{'path':'completion_work/qa/external_net_sales_cases.csv','sha256':sha(OUT/'external_net_sales_cases.csv')},
 'registry_calendar_crosscheck':[{k:v for k,v in registry[r['app_id']].items() if k in ['appid','name','in_new_historical_sales_frame','gamalytic_firstReleaseDate_utc','archive_launch_utc','archive_launch_type','first_paid_instant_verified']} for r in rows],
 'source_files':sources}
(OUT/'external_net_sales_cases_provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:provenance[k] for k in ['status','cases','new_independent_sales_targets_discovered','target_table']},indent=2))
