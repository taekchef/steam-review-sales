"""All 33 bounded primary-source dispositions and separate earlier-paid windows.

This does not assert the earliest paid launch. It leaves the frozen main table
unchanged and supplies one continuous, earlier public paid phase per app when
that phase has a primary calendar date and both estimated-copy endpoints.
"""
from __future__ import annotations
import collections,csv,datetime as dt,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'completion_work/targets/ea_playtime_diagnostic'
RAW=OUT/'raw'
SOURCE=ROOT/'completion_work/targets/all_history_game_targets.csv'
OBS=ROOT/'fullscale_work/new_history/outputs/nicokuo_monthly_observations.parquet'
sys.path.insert(0,str(ROOT/'fullscale_work/launch/deps'))
sys.path.insert(0,str(Path(__file__).parent))
import pyarrow.parquet as pq
from build_provider_anchor_supplement import target_for_date

def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def yes(v):return str(v).lower() in ('true','1','1.0')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def savecsv(p,data):
 fields=list(dict.fromkeys(k for r in data for k in r))
 with p.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(data)

# The narrative here is paraphrased evidence, not a reconstructed transaction
# or a claim of an exhaustive first-paid-access investigation.
CASES={}
def case(aid,date,access,required,ea,continuous,earlier,reason,urls,files=(),gids='',precision='official_calendar_date_UTC_calendar_assignment_assumed',status='primary_earlier_continuous_paid_phase'):
 CASES[aid]={'scenario_anchor_date':date,'access_type':access,'verified_reanchor_required':required,
 'verified_steam_ea_reanchor_required':ea,'continuous_public_paid_access':continuous,
 'earlier_limited_paid_beta_or_backer_access':earlier,'disposition_status':status,
 'anchor_scope_note':reason,'anchor_source_urls':'|'.join(urls),'anchor_evidence_files':'|'.join(files),
 'anchor_news_gids':gids,'anchor_date_precision':precision}

case(252490,'2013-12-11','public_steam_early_access',True,True,True,'unknown',
 'Facepunch dated the Steam Early Access purchase launch to 2013-12-11. The archived estimate history begins in 2015, so the new original-period label cannot be bounded.',
 ['https://rust.facepunch.com/news/release-date','https://rust.facepunch.com/news/early-access-release'],['raw/rust_release_date.html','raw/rust_ea_release.html'])
case(211820,'2013-12-04','public_paid_beta_steam_early_access',True,True,True,'unknown',
 'Developer blog and lead developer beta thread identify December 4, 2013 and explain purchase/preorder access. This is earlier than the current full release date; archive starts 2015.',
 ['https://playstarbound.com/december-4th/','https://community.playstarbound.com/threads/beta-release-discussion-december-4th-all-beta-discussion-goes-here-other-threads-deleted.25665/'],['ea_diag_early_sources.json','ea_diag_anchor_evidence_supplement.json'])
case(686810,'2019-06-06','public_steam_early_access_after_paid_limited_beta',True,True,True,'verified',
 'Developer launch announcement and current official store agree on June 6 Steam EA. Paid preorder packs also admitted players to finite April/May beta events, including April 5. June 6 is the continuous public EA phase, not verified earliest paid contact.',
 ['https://store.steampowered.com/app/686810/','https://www.team17.com/news/team17-partners-with-expression-games-for-hell-let-loose-co-development'],['raw/686810_news_before_2019-06-08.json','raw/686810_store.html','raw/hll_team17_history.html'],'2411028931139445766|2465065785298244385')
case(232090,'2015-04-21','public_steam_early_access',True,True,True,'prelaunch_test_payment_not_established',
 'Tripwire April 21 launch announcement explicitly states Steam Early Access now available at USD 29.99. April 17/18 stress tests are separately recorded; they do not establish earlier paid public access.',
 ['https://store.steampowered.com/news/posts/?appids=232090&enddate=1429889831&feed=steam_community_announcements'],['raw/232090_allnews_before_2015-04-23.json'],'517128413781350853')
case(1217060,'','public_steam_early_access_date_conflict',True,True,False,'unknown',
 'Current official store prints EA May 5, 2020, but publisher announcement dated 2020-05-24 UTC says EA starts today. Both precede the 2021 main anchor; neither is silently selected as the earliest calendar date. Old window removed only in replacement scenario; no replacement collected.',
 ['https://store.steampowered.com/app/1217060/','https://steamcommunity.com/games/1217060/announcements/detail/2188132457786546476'],['raw/1217060_store.html','raw/1217060_news_before_2020-05-25.json'],'3112496281301196604',status='earlier_paid_EA_verified_initial_calendar_conflicted')
case(344760,'','earlier_public_paid_alpha_or_early_access_exact_date_unresolved',True,False,False,'unknown',
 'Official alpha update exists on March 13, 2015 and Valve advertises a 60% purchase discount on October 23, before the December main anchor. March 11 found in secondary material is not promoted to a verified date. No replacement date assigned.',
 ['https://store.steampowered.com/news/posts/?enddate=1445621279&feed=all'],['raw/344760_allnews_before_2015-03-14.json','ea_diag_sources_batch4.json'],'515999415031434981',status='earlier_paid_access_verified_exact_calendar_unresolved')
case(1171690,'2023-08-17','public_paid_founder_pack_steam_early_access',True,True,True,'prior_closed_test_payment_not_established',
 'Official announcement says Steam launch and Founder Packs on sale August 17 at 12 p.m. CT. August 18 apology confirms yesterday paid Founder Pack access and server capacity failures. Service was intended as continuous, not a designed finite beta.',
 ['https://store.steampowered.com/app/1171690/'],['raw/1171690_news_before_2023-08-19.json','raw/1171690_store.html'],'5839532486227029519|5127964289177967631')
case(306130,'2014-07-17','original_paid_steam_release_before_later_edition',True,False,True,'unknown',
 'Valve product release announcement July 17, 2014 says now on Steam at 50% off. The later 2017 official metadata date is not first Steam availability. Archive begins 2015, after original endpoints.',
 ['https://store.steampowered.com/oldnews/13925'],['raw/eso_valve_launch.html'])
case(402710,'2016-09-28','public_steam_early_access',True,True,True,'unknown',
 'Developer FAQ explicitly gives September 28, 2016 Early Access and USD 24.99; official launch announcement and current store agree.',
 ['https://www.osirisnewdawn.fenixfire.com/faq.html','https://store.steampowered.com/app/402710/'],['raw/osiris_official_faq.html','raw/402710_news_before_2016-09-30.json','raw/402710_store.html'])
case(12210,'','original_paid_steam_release_before_same_app_reissue',True,False,False,'unknown',
 'Rockstar 2020 update explicitly upgrades existing Steam GTA IV owners to Complete Edition. A Valve 2013 paid discount proves earlier commercial Steam availability. Exact original calendar date is not re-established here; original endpoints precede the 2015 archive.',
 ['https://store.steampowered.com/oldnews/10240'],['raw/12210_news_before_2020-03-25.json','ea_diag_sources_batch11.json','ea_diag_anchor_evidence_supplement.json'],'2578811485589195206',status='earlier_paid_access_verified_exact_calendar_not_recovered')
case(290080,'','public_steam_early_access_initial_day_unresolved',True,True,False,'unknown',
 'Developer October 6, 2014 announcement explicitly says Steam EA is already available, and developer later reports copies sold in that period. September 19 roadmap is consistent but not alone exact launch-day proof; no fabricated day is used. 2015 history cannot cover 2014 endpoints.',
 ['https://www.moddb.com/games/life-is-feudal/news/life-is-feudal-your-own-available-now-on-steam-early-access','https://www.moddb.com/games/life-is-feudal/news'],['raw/290080_news_before_2014-09-22.json','ea_diag_sources_batch10.json','ea_diag_sources_batch11.json'],status='earlier_paid_EA_verified_initial_calendar_not_recovered')
case(328070,'2014-11-04','public_steam_early_access',True,True,True,'unknown',
 'Current official store and Steam Support give November 4, 2014; developer Early Access FAQ is timestamped November 5 00:08 UTC. Treat November 4 only as a printed calendar anchor with possible adjacent-day clock ambiguity. Archive starts 2015 so neither day is usable.',
 ['https://store.steampowered.com/app/328070/','https://help.steampowered.com/en/wizard/HelpWithGameTechnicalIssue?appid=328070'],['raw/328070_store.html','raw/328070_allnews_before_2014-11-07.json'],'4249665521681234638',precision='official_calendar_date_with_adjacent_day_publication_clock_ambiguity')
case(360430,'2016-10-07','original_paid_steam_release_before_definitive_edition',True,False,True,'unknown',
 '2K Steam announcements explicitly schedule October 7 launch and discuss day-one purchases, preorder buyers, and paid expansions; October 8 patch confirms already released. May 2020 is the later definitive-edition metadata phase.',
 ['https://store.steampowered.com/news/?appids=360430'],['raw/360430_news_before_2016-10-09.json'],'4249665521682819536|4249665521682819905|4249665521682818661')
case(581320,'','limited_paid_preorder_beta',True,False,False,'verified',
 'Focus announces paid Steam preorders with exclusive beta August 9-13 and a subsequent beta from August 30. A limited test is not a continuous launch week; history begins November 2018 and cannot bound the first test endpoints. Remove late window in this sensitivity without substituting a finite beta.',
 ['https://www.focus-entmt.com/en/news/check-out-the-intense-new-raw-gameplay-footage-for-insurgency-sandstorm-and-prepare-for-the-first-exclusive-pre-order-beta-on-august-9'],['raw/insurgency_preorder_beta.receipt.json','ea_diag_anchor_evidence_supplement.json'],status='earlier_paid_limited_beta_no_comparable_replacement')
case(285190,'','free_open_beta_before_matching_main_release',False,False,False,'not_established',
 'Relic launches April 27, 2017, agreeing with the main date, and separately offers an open beta April 21-24 through registration. That earlier open test does not establish a previous paid launch. High playtime alone does not justify a date replacement.',
 ['https://store.steampowered.com/news/?appids=285190'],['raw/285190_news_before_2017-04-29.json'],'3819571572131183396|3819571572131183609',status='main_date_supported_earlier_paid_access_not_verified')
case(285920,'2015-02-06','public_steam_early_access_after_paid_beta',True,True,True,'verified',
 'Payload Studios announces public Steam EA February 6 and the dated EA release notes confirm it. Earlier Steam beta updates include a September 24, 2014 purchase-the-Beta link. February 6 is a later continuous public EA phase, not the earliest paid beta; this limitation is retained.',
 ['https://www.moddb.com/games/terratech/news/ready-for-launch','https://payloadstudios.com/press-kit/'],['raw/285920_allnews_before_2015-02-08.json','ea_diag_sources_batch10.json'],'3819571572131215468|3819571572131217240')
case(320240,'2016-07-26','public_steam_early_access_after_backer_prealpha',True,True,True,'verified',
 'Compulsion official July 26 now-live announcement and July 6 price notice specify Steam EA at USD 29.99. April 2016 Steam pre-alpha for backers was already available. Public EA date is a conditional phase anchor, not the earliest paid contact.',
 ['https://store.steampowered.com/news/posts/?appids=320240&enddate=1468015403'],['raw/320240_news_before_2016-07-28.json'],'4249665521681184438|4249665521681184850|4249665521681185901')
case(359320,'','no_verified_earlier_paid_steam_date',False,False,False,'unknown',
 'Current Steam date April 2, 2015 agrees with main. Earlier releases outside Steam do not by themselves justify moving the Steam window. Bounded primary check did not establish an earlier paid Steam calendar anchor.',
 ['https://store.steampowered.com/app/359320/'],['raw/359320_store.html'],status='earlier_paid_steam_anchor_unknown')
case(360170,'2015-10-29','public_steam_early_access',True,True,True,'unknown',
 '505 developer announcement moved EA launch to October 29; same-day game-is-live announcement mentions early-supporter discount and Valve confirms paid EA with 20% off.',
 ['https://store.steampowered.com/news/posts/?enddate=1446229139&feed=all'],['raw/360170_news_before_2015-10-31.json'],'378660375672698669|371903707739685749')
case(371570,'','no_verified_earlier_paid_steam_date',False,False,False,'unknown',
 'Official current store date June 5, 2015 agrees with the frozen main anchor. No primary earlier paid Steam launch established in bounded check; abnormal playtime alone is insufficient.',
 ['https://store.steampowered.com/app/371570/'],['raw/371570_store.html'],status='earlier_paid_steam_anchor_unknown')
case(454350,'2017-01-26','public_steam_early_access',True,True,True,'earlier_test_payment_not_established',
 'Driven Arts January 11 roadmap dates EA January 26, and January 26 announcement says now in Steam EA and links the store. Earlier key giveaways do not establish a paid beta. Historical positive price and public purchase edition support this conditional paid phase; exact launch price not verified.',
 ['https://store.steampowered.com/news/?appids=454350'],['raw/454350_news_before_2017-01-28.json'],'83715191686866272|84840457392869557')
case(513710,'','main_already_uses_initial_steam_early_access_date',False,False,False,'unknown',
 'Current official EA date August 29, 2018 equals frozen main date. The later full release is not being used here. More-than-week playtime is not itself evidence that the current anchor is the wrong phase.',
 ['https://store.steampowered.com/app/513710/'],['raw/513710_store.html'],status='main_EA_calendar_supported')
case(552500,'','paid_preorder_test_and_beta_before_launch',True,False,False,'verified',
 'Fatshark admitted all Steam preorder buyers to February 15 closed test (separate test app 737010), February 22 beta, and February 28 preorder beta. The earliest test is not a continuous public base-game launch; archive starts March 8 and cannot bound early endpoints. Do not assert these test hours automatically carried into this app.',
 ['https://store.steampowered.com/news/?appids=552500'],['raw/552500_news_before_2018-03-02.json'],'3263292131052323308|2361446846766862064|4249665521686955276',status='earlier_paid_limited_test_no_comparable_replacement')
case(582660,'','no_verified_earlier_paid_steam_date',False,False,False,'unknown',
 'Current Steam May 24, 2017 date agrees with main; earlier non-Steam client access cannot automatically replace Steam entry. Bounded primary check leaves prior paid Steam start unresolved.',
 ['https://store.steampowered.com/app/582660/'],['raw/582660_store.html'],status='earlier_paid_steam_anchor_unknown')
case(627270,'2017-11-14','original_paid_steam_release_before_later_metadata_date',True,False,True,'earlier_open_beta_not_a_paid_launch',
 'Valve original release announcement explicitly says now on Steam November 14, 2017; main metadata instead says November 30. Archive only begins November 30, so day7 lacks a left bracket and this sensitivity removes the late original window without a replacement.',
 ['https://store.steampowered.com/oldnews/34611'],['raw/injustice2_valve_launch.html'])
case(637090,'','paid_backer_targeted_beta_separate_from_release',True,False,False,'verified',
 'Paradox August 14, 2017 confirms an ongoing Backer Beta open to paid late backers; developer BackerKit FAQ says beta is Steam-only and preorder upgrades receive an invoice. Original manual calls it a targeted test rather than an EA game release. Exact first date and same-app transfer are not asserted; no comparable earlier archive label.',
 ['https://www.paradoxinteractive.com/media/press-releases/press-release/battletech-will-release-in-2018','https://battletech.backerkit.com/faq','https://forumcontent.paradoxplaza.com/public/344067/manual.pdf'],['ea_diag_sources_batch9.json','ea_diag_sources_batch10.json'],status='earlier_paid_backer_test_no_comparable_replacement')
case(702890,'2018-06-05','original_paid_steam_release_before_later_edition',True,False,True,'unknown',
 'Arc System Works original June 5, 2018 press release explicitly includes Steam PC and USD 49.99 standard digital. Current direct old URL redirects to the news index; retrieved search cache of publisher article is retained and marked as such, not falsely described as current direct article HTML.',
 ['https://www.arcsystemworks.com/blazblue-cross-tag-battle-officially-launches/'],['ea_diag_sources_batch8.json','raw/blazblue_publisher_launch.receipt.json'])
case(1030210,'2020-06-13','public_steam_early_access',True,True,True,'prior_alpha_beta_payment_not_established',
 'Echtra publisher announcement June 13, 2020 states Steam EA now available USD 29.99, agreeing with current official EA metadata. Former alpha/closed-beta testers are acknowledged separately, with no established prior paid date.',
 ['https://store.steampowered.com/app/1030210/'],['raw/1030210_allnews_before_2020-06-15.json','raw/1030210_store.html'],'3309530667983962366|3309530667983992334')
case(1238810,'2020-06-11','original_paid_steam_release_before_later_edition',True,False,True,'earlier_nonsteam_play_not_a_Steam_anchor',
 'EA official Battlefield Returns to Steam says June 11, 2020 including Battlefield V Year 2 Edition. Current October 22 metadata is later. This changes the Steam entry date only; prior Origin/console play is not reclassified as earlier Steam launch. Live direct fetch was 404 but current primary web retrieval is preserved.',
 ['https://careers.ea.com/games/battlefield/news/battlefield-returns-to-steam'],['ea_diag_sources_batch7.json','raw/bf5_ea_steam_launch.receipt.json'])
case(1504570,'','official_date_timezone_difference_only',False,False,False,'unknown',
 'Current store prints EA April 14, 2022 while frozen official UTC metadata is April 15. This is a one-day clock convention discrepancy, not proof of a previous EA phase. Without an exact paid unlock instant this audit does not choose a different UTC date.',
 ['https://store.steampowered.com/app/1504570/'],['raw/1504570_store.html'],precision='one_day_store_vs_UTC_metadata_ambiguity',status='adjacent_day_clock_uncertainty_no_verified_phase_reanchor')
case(1551360,'2021-11-05','premium_edition_continuous_early_unlock',True,False,True,'unknown',
 'Official Forza announcement specifies Steam global Premium early unlock November 5 at 12:01 a.m. EDT = 04:01 UTC. November 9 main date is standard launch. Review window uses the declared UTC calendar day, not a rolling 168-hour period from 04:01.',
 ['https://forza.net/news/forza-horizon-5-early-access'],['raw/forza5_early_access.html'],precision='official_exact_Steam_unlock_2021-11-05T04:01:00Z_mapped_to_UTC_day')
case(215280,'2012-08-08','original_paid_game_before_F2P_relaunch_same_app',True,False,True,'unknown',
 'Valve records original The Secret World Steam release August 8, 2012 and December 2012 pay-once change; developer FAQ says Secret World Legends is a free-to-play relaunch with Steam July 31, 2017. This app already fails positive-price eligibility in main; retain diagnosis, no extra sample and no 2012 archive target.',
 ['https://store.steampowered.com/oldnews/8586','https://www.secretworldlegends.com/faq/','https://store.steampowered.com/oldnews/?appgroupname=Secret+World+Legends&appids=215280&enddate=1451635200&feed=steam_release'],['raw/secretworld_valve_launch.html','raw/secretworld_paid_2012.html','ea_diag_sources_batch7.json'])
case(1517290,'2021-11-12','premium_edition_continuous_early_unlock_after_limited_beta',True,False,True,'verified',
 'EA November 10 briefing explicitly gives Gold/Ultimate full continuous early access from November 12, distinct from 10-hour subscription trial. Official October beta also permitted paid-preorder access from October 6 before free opening. November 12 is the continuous retail phase, not first paid beta contact.',
 ['https://www.ea.com/inside-ea/news/battlefield-briefing-get-ready-for-launch','https://www.ea.com/en-gb/games/battlefield/battlefield-2042/news/battlefield-briefing-progression-and-cosmetics'],['raw/bf2042_ea_early_unlock.html','raw/1517290_allnews_before_2021-11-14.json','ea_diag_sources_batch9.json'],'4186653626162661514')

def main():
 before=sha(SOURCE)
 frozen=rows(OUT/'input33_playtime_diagnostic_frozen.csv')
 originalids={int(r['app_id']) for r in rows(OUT/'input31_playtime_diagnostic.csv')}
 assert len(CASES)==33 and set(CASES)=={int(r['app_id']) for r in frozen}
 allrows={int(r['app_id']):r for r in rows(SOURCE)}
 curves=collections.defaultdict(list)
 tab=pq.read_table(OBS,filters=[('app_id','in',[str(a) for a in CASES])])
 for r in tab.to_pylist():
  try:value=int(r['cumulative_copies_estimate'])
  except (ValueError,TypeError):continue
  curves[int(r['app_id'])].append((dt.datetime.fromisoformat(r['observed_at_naive']),value,r['source_file'],int(r['source_row'])))
 for seq in curves.values():seq.sort()
 statuses=[];targets=[];alltargets=[]
 for inp in frozen:
  aid=int(inp['app_id']);old=allrows[aid];decision=CASES[aid]
  files=[]
  for rel in decision['anchor_evidence_files'].split('|'):
   p=OUT/rel
   files.append({'path':str(p.relative_to(ROOT)),'exists':p.exists(),'sha256':sha(p) if p.exists() else None})
  row={'app_id':aid,'name':old['name'] or inp['name'],'original_diagnostic31':aid in originalids,
       'old_official_launch_date_utc':old['launch_date_utc'],'old_window_start':old['window_start'],'old_window_end':old['window_end'],
       'old_auxiliary_interval_analysis_candidate':yes(old['auxiliary_interval_analysis_candidate']),
       'review_count_above_7d_minutes':inp.get('review_count_above_7d_minutes') or inp.get('eligible_playtime_records_above_7_calendar_days'),
       'maximum_playtime_at_review_minutes':inp.get('maximum_playtime_at_review_minutes') or inp.get('max_eligible_playtime_at_review_minutes'),
       'main_table_modified':False,'playtime_threshold_alone_implies_reanchor':False,**decision,
       'first_paid_launch_verified':False,'strict_original_training_ready':False,
       'independent_actual_sales':False,'anchor_evidence_receipts_json':json.dumps(files,ensure_ascii=False),
       'new_target_available':False,'collection_requested':False,'replacement_target_unavailable_reason':'no_comparable_verified_continuous_calendar_date'}
  date=decision['scenario_anchor_date']
  if date:
   date=dt.date.fromisoformat(date)
   assert date<dt.date.fromisoformat(old['launch_date_utc'])
   start=int(dt.datetime.combine(date,dt.time.min,tzinfo=dt.timezone.utc).timestamp())
   item={**row,'window_id':f'verifiedearlypaid_{aid}_{date:%Y%m%d}',
        'scenario':'verified_early_paid_anchor_replacement','protocol':'verified_early_paid_calendar_day1_to_day7_v1',
        'window_protocol_id':'verified_early_paid_calendar_day1_to_day7_v1',
        'review_window_protocol_id':'verified_early_paid_calendar_day1_to_day7_v1',
        'anchor_date_utc':date.isoformat(),'scenario_anchor_date':date.isoformat(),'launch_date_utc':date.isoformat(),
        'model_launch_anchor_date':date.isoformat(),'launch_ts':start,'canonical_launch_ts':start,
        'launch_ts_is_calendar_midnight_proxy':True,'canonical_launch_basis':'primary_earlier_continuous_public_paid_phase_calendar_assumption',
        'window_start':start,'window_end':start+604799,'forecast_time_utc':dt.datetime.fromtimestamp(start+604800,dt.timezone.utc).isoformat(),
        'target_metric':'conditional_increment_in_third_party_cumulative_copies_estimate',
        'target_definition':'C(day60_end)-C(day7_end); declared earlier continuous paid phase UTC calendar date is day1',
        'history_clock_assumption':'source naive observation times treated as UTC; printed primary date assigned to UTC calendar',
        'history_monotonicity_assumed_between_points':True,'source_actually_available_then':False,
        'target_point_observed':False,'net_refunds_verified':False,
        'source_historical_price_positive':yes(old['source_historical_price_positive']),
        'source_historical_price_usd':old['source_historical_price_usd'],'official_is_game':yes(old['official_is_game']),
        'source_commit':old['source_commit'],'source_url':old['source_url'],
        'source_early_access_flag':old['source_early_access_flag'],
        'source_observations_file':str(OBS.relative_to(ROOT))}
   item.update(target_for_date(date,curves[aid]))
   candidate=(decision['continuous_public_paid_access'] and item['conditional_target_available']
              and yes(old['official_is_game']) and yes(old['source_historical_price_positive']))
   reason=item['target_unavailable_reason']
   if not yes(old['source_historical_price_positive']):reason+='|positive_historical_price_not_observed'
   item.update(early_paid_sensitivity_candidate=candidate,auxiliary_interval_analysis_candidate=candidate,
               collection_requested=candidate,new_target_available=item['conditional_target_available'],
               replacement_target_unavailable_reason=reason if not candidate else '')
   alltargets.append(item)
   if candidate:targets.append(item)
   row.update(new_target_available=item['conditional_target_available'],collection_requested=candidate,
              replacement_target_unavailable_reason=reason if not candidate else '',new_window_id=item['window_id'])
  statuses.append(row)
 assert len(statuses)==33 and len({r['app_id'] for r in targets})==len(targets)
 assert all(r['verified_reanchor_required'] and r['continuous_public_paid_access'] for r in targets)
 assert sha(SOURCE)==before
 savecsv(OUT/'all33_anchor_dispositions.csv',statuses)
 savecsv(OUT/'all31_anchor_dispositions.csv',[r for r in statuses if r['original_diagnostic31']])
 savecsv(OUT/'verified_early_paid_all_date_target_states.csv',alltargets)
 savecsv(OUT/'verified_early_paid_replacement_targets.csv',targets)
 savecsv(OUT/'verified_early_paid_review_windows.csv',targets)
 (OUT/'source_decisions.json').write_text(json.dumps(CASES,ensure_ascii=False,indent=2)+'\n')
 summary={'built_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'diagnostic_games':33,'original_diagnostic_games':31,
  'verified_earlier_paid_access_requires_removal_of_late_window':sum(r['verified_reanchor_required'] for r in statuses),
  'verified_steam_EA_subset':sum(r['verified_steam_ea_reanchor_required'] for r in statuses),
  'continuous_phase_calendar_dates_evaluated':len(alltargets),'collectable_new_windows':len(targets),
  'available_replacements_from_old_main_eligible':sum(r['old_auxiliary_interval_analysis_candidate'] for r in targets),
  'available_new_additions_from_old_main_ineligible':sum(not r['old_auxiliary_interval_analysis_candidate'] for r in targets),
  'requires_reanchor_no_usable_replacement':sum(r['verified_reanchor_required'] and not r['collection_requested'] for r in statuses),
  'old_main_eligible_removed_without_new_target':sum(r['verified_reanchor_required'] and not r['collection_requested'] and r['old_auxiliary_interval_analysis_candidate'] for r in statuses),
  'no_verified_reanchor':sum(not r['verified_reanchor_required'] for r in statuses),
  'all_windows_brackets_at_most35d':sum(r['brackets_each_at_most35_days'] for r in targets),
  'independent_actual_sales_added':0,'strict_original_training_ready_added':0,
  'first_paid_launch_verified_added':0,'main_csv_sha256_preserved':before,
  'scope':'earlier continuous public paid phase sensitivity; earliest paid contact is not claimed; finite beta windows are not mixed with continuous retail windows',
  'merge_rule':'remove all verified_reanchor_required app_ids from main; add only their complete valid new windows once per app; never duplicate old and new windows; retain fixed main calendar split boundaries',
  'new_target_windows':[{'app_id':r['app_id'],'name':r['name'],'anchor':r['scenario_anchor_date'],'target_lower':r['target_lower'],'target_upper':r['target_upper'],'width_days7':r['d7_bracket_width_days'],'width_days60':r['d60_bracket_width_days']} for r in targets]}
 (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
