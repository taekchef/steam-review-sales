"""Write independent pre-result code review and 911 Operator source verification.

No final model results or held-out pain annotations are read by this script.
"""
from pathlib import Path
import csv
import datetime as dt
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def writejson(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


now = dt.datetime.now(dt.timezone.utc).isoformat()
files = [ROOT / "completion_work/analysis" / name for name in
         ("interval_model.py", "run_interval_research.py", "ANALYSIS_PLAN.md")]
qa = {
    "reviewed_utc": now,
    "reviewer": "historical_targets_independent_subagent",
    "scope": "static code, mathematical derivation and synthetic numerical checks only",
    "status": "no_blocking_code_issue_after_three_verified_fixes",
    "final_results_inspected": False,
    "third_batch_pain_blind_annotations_inspected": False,
    "final_result_verification_pending": True,
    "reviewed_file_sha256": {str(p.relative_to(ROOT)): digest(p) for p in files},
    "resolved_issues": [
        "validation labels also purged before first test forecast, preventing hyperparameter leakage",
        "same-provider non-EA sensitivity excludes provider first-versus-full release conflicts",
        "non-converged final and tuning interval fits raise an exception"
    ],
    "count_likelihood_boundary_check": "pass",
    "analytic_gradient_check": "pass",
    "synthetic_gradient_central_difference_h": 0.0001,
    "synthetic_gradient_max_absolute_difference": 4.1534039352253416e-7,
    "preprocessing_training_only": True,
    "negative_provider_window_supplement_must_remain_separate": True,
    "remaining_interpretation_limits": [
        "IID game bootstrap conditions on fitted models and does not cover training, cluster, source, date or measurement uncertainty",
        "paired MAE bootstrap outer envelope is not a point-identified true-error confidence interval",
        "right-bracket purge is not proof of historical publication or revision availability",
        "provider estimate may itself use review and playtime signals",
        "ANALYSIS_PLAN old v2.0 paragraph should be aligned with frozen v3 and v2.1 sensitivity"
    ],
    "report_path": "completion_work/qa/independent_analysis_review.md"
}
if "--income-only" not in sys.argv:
    writejson(OUT / "model_review_qa.json", qa)
    writejson(ROOT / "completion_work/targets/model_review_qa.json", qa)

pdf = ROOT / "completion_work/actual_sources/playway_2021.pdf"
prospectus = OUT / "gameops_2020_prospectus.pdf"
source_url = "https://www.playway.com/images/pdf/polroczny/SF2021Q2www/PlayWay_SSF%20IIq%202021%20end-sig-sig.pdf"
release_url = "https://store.steampowered.com/news/posts/?appids=503560&enddate=1491066765&feed=steam_community_announcements"
row = {
    "app_id": 503560,
    "name": "911 Operator",
    "first_paid_release_date": None,
    "first_paid_release_date_missing_reason": "first paid playable date across Kickstarter alpha and Steam not verified",
    "steam_public_paid_release_date": "2017-02-24",
    "model_launch_anchor_date": "2017-02-24",
    "model_launch_anchor_scope": "publicly purchasable Steam 1.0 release; disputed-first-paid sensitivity only",
    "release_anchor_verified": True,
    "first_any_paid_playable_date_verified": False,
    "earlier_paid_access_evidence": True,
    "earlier_access_evidence_date": "2016-08-16",
    "earlier_access_note": "official announcement offered alpha to qualifying Kickstarter backers; later beta and February 17 pre-release precede February 24 public sale",
    "R30_usd": 817000,
    "R60_usd": 982000,
    "R31_60_usd": 165000,
    "R30_thousand_usd_reported": 817,
    "R60_thousand_usd_reported": 982,
    "source_reporting_unit_usd": 1000,
    "source_rounding_rule_known": False,
    "target_metric": "Steam gross revenue days31to60, difference of reported cumulative figures",
    "target_period_day1_convention": "2017-02-24 is day1 under public-release scenario",
    "target_period_start_date": "2017-03-26",
    "target_period_end_date": "2017-04-24",
    "day7_date": "2017-03-02",
    "day30_date": "2017-03-25",
    "source_url": source_url,
    "source_date": "2021-09-30",
    "source_period": "PlayWay consolidated half-year financial report 2021 H1",
    "source_page": 23,
    "source_section": "5.3",
    "source_column": "911",
    "source_pdf_sha256": digest(pdf),
    "source_pdf_local_path": str(pdf.relative_to(ROOT)),
    "gross_definition": "gross before platform commissions, local taxes and returns per report footnote",
    "platform": "Steam",
    "base_game_only": None,
    "dlc_scope_status": "unknown; 911 column has no DLC footnote but base-only exclusion is not explicit",
    "same_day_paid_dlc": "911 Operator - Special Resources, released 2017-02-24",
    "target_scope_note": "independent issuer-disclosed gross revenue, not units or net sales; possible DLC scope, earlier paid alpha and unreconciled prior-report R60 conflict; public Steam-release calendar and single-report 2021H1 figures used only in disputed sensitivity",
    "source_version_conflict": True,
    "earlier_R60_usd": 779000,
    "earlier_R60_source_date": "2021-04-30",
    "earlier_R60_source_page": 20,
    "earlier_R60_source_section": "17.3",
    "earlier_R60_source_url": "https://www.playway.com/images/raporty/raporty%20roczne/2020%20-%20Sprawozdanie%20z%20dzia%C5%82alno%C5%9Bci%20PLAYWAY%20S.A.%20oraz%20GK%20PLAYWAY%20S.A.%20za%202020%20r.pdf",
    "earlier_R60_source_sha256": "0bf19c5419dd05d34a429886c2addc55f6666adc605e2263647241d026ba4148",
    "source_version_conflict_resolution": "unresolved; earlier report has 60-day 779k and no 30-day total, later same-report pair is 817k/982k; do not combine versions or assume a documented correction",
    "actual_revenue_truth_status": "issuer_disclosed_value_with_conflicting_prior_version",
    "strict_scope_compatible": False,
    "eligible_for_original_day8to60_units": False,
    "eligible_for_income_core9": False,
    "eligible_for_disputed_actual_income_sensitivity": True,
    "independent_actual_revenue": True,
    "independent_actual_unit_sales": False,
    "steam_release_source_url": release_url,
    "publisher_release_source_url": "https://www.gameops.pl/wp-content/uploads/2020/03/2020-03-03-Games-Operators-S.A._prospekt_do-publikacji.pdf",
    "publisher_release_source_page": 83,
    "publisher_prospectus_sha256": digest(prospectus),
    "verified_utc": now,
}
writejson(OUT / "911_operator_income_verification.json", row)
with (OUT / "911_operator_actual_income_addition.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(row))
    writer.writeheader()
    writer.writerow(row)
print(json.dumps({"qa_status": qa["status"], "911_addition": str(OUT / "911_operator_actual_income_addition.csv"), "R31_60_usd": row["R31_60_usd"], "strict_scope_compatible": False}, ensure_ascii=False))
