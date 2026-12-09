"""Build auditable one-game target tables without midpoint imputation.

Source monthly observations remain untouched. The official UTC scenario matches
the existing review window. A civil-time-zone envelope is a sensitivity case,
not proof of source clock semantics. This script makes no actual-sales claims.
"""
from __future__ import annotations

import bisect
import collections
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1]
FULL = ROOT / "fullscale_work"
sys.path.insert(0, str(FULL / "launch/deps"))
import pyarrow as pa
import pyarrow.parquet as pq

SRC = FULL / "new_history/outputs/nicokuo_calendar_endpoint_brackets.csv"
OBS = FULL / "new_history/outputs/nicokuo_monthly_observations.parquet"
OFFICIAL = FULL / "launch/history_frame_official_anchors/official_history_anchors.csv"


def yes(x):
    return str(x).lower() in ("1", "true")


def number(x):
    return float(x) if x not in ("", None) else None


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def dumpcsv(path, items):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(items[0]))
        w.writeheader()
        w.writerows(items)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    by_kind = collections.defaultdict(dict)
    for r in rows(SRC):
        if r["endpoint_convention"] == "inclusive_calendar":
            by_kind[r["anchor_kind"]][r["app_id"]] = r
    official = {r["app_id"]: r for r in rows(OFFICIAL)}
    observed = collections.defaultdict(list)
    for r in pq.read_table(OBS).to_pylist():
        observed[r["app_id"]].append((dt.datetime.fromisoformat(r["observed_at_naive"]),
                                      float(r["cumulative_copies_estimate"]),
                                      r["source_file"], int(r["source_row"])))
    for seq in observed.values():
        seq.sort()
    output = []
    variant_output = []
    for aid, base in sorted(by_kind["source_releaseDate"].items(), key=lambda x: int(x[0])):
        o = official.get(aid, {})
        h = by_kind["official_utc_calendar_history_utc_assumption"].get(aid, {})
        p = by_kind["provider_firstReleaseDate_precision_guard"].get(aid, {})
        reasons = []
        is_game = yes(o.get("official_is_game"))
        old_known_ea = yes(o.get("known_ea_exit_without_earlier_supported_anchor"))
        # The frozen source marked any planned EA-exit date as an actual exit.
        # A still-EA item whose initial official date precedes its exit date
        # has an available initial EA anchor. Keep the date; repair only the
        # mistaken hold flag. Never reinterpret original_release_date as a
        # Steam-specific launch date without evidence of that meaning.
        planned_exit_false_positive = bool(
            old_known_ea and yes(o.get("official_is_early_access_now"))
            and o.get("canonical_launch_ts")
            and o.get("official_release_from_early_access_ts")
            and int(o["canonical_launch_ts"]) < int(o["official_release_from_early_access_ts"])
            and o.get("pinned_history_launch_type") != "ea_exit"
        )
        known_ea = old_known_ea and not planned_exit_false_positive
        paid = yes(base.get("source_price_positive"))
        available = yes(h.get("interval_usable_under_monotone_calendar_proxy_assumption"))
        day = o.get("canonical_launch_utc_date") or None
        if not is_game:
            reasons.append("official_type_not_confirmed_base_game")
        if known_ea:
            reasons.append("known_early_access_exit_without_initial_anchor")
        if not paid:
            reasons.append("positive_historical_price_not_observed")
        if not day:
            reasons.append("official_launch_anchor_unavailable")
        if not available:
            reasons.append("two_endpoint_brackets_unavailable")
        lower = number(h.get("conditional_interval_lower"))
        upper = number(h.get("conditional_interval_upper"))
        bw7 = number(h.get("d7_bracket_width_days"))
        bw60 = number(h.get("d60_bracket_width_days"))
        history = observed.get(aid, [])
        start = int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp()) if day else None
        row = {
            "app_id": int(aid), "name": base["name"],
            "launch_date_utc": day,
            "canonical_launch_ts": int(o["canonical_launch_ts"]) if o.get("canonical_launch_ts") else None,
            "canonical_launch_basis": o.get("canonical_launch_basis"),
            "window_protocol_id": "steam_utc_launch_date_calendar_day1_to_day7_v1",
            "window_start": start, "window_end": start + 604799 if start is not None else None,
            "day7_date": h.get("day7_target_date") or None,
            "day60_date": h.get("day60_target_date") or None,
            "target_metric": "conditional_increment_in_third_party_cumulative_copies_estimate",
            "target_definition": "C(day60_end) minus C(day7_end); release calendar date is day1",
            "target_lower": lower, "target_upper": upper,
            "target_width": upper - lower if available else None,
            "target_point_observed": False,
            "independent_actual_sales": False,
            "net_refunds_verified": False,
            "first_paid_launch_verified": False,
            "history_clock_assumption": "history naive strings assumed UTC",
            "history_monotonicity_assumed_between_points": True,
            "d7_bracket_width_days": bw7, "d60_bracket_width_days": bw60,
            "brackets_each_at_most35_days": bool(available and max(bw7, bw60) <= 35),
            "official_is_game": is_game,
            "official_known_ea_exit_without_earlier_anchor": known_ea,
            "old_official_ea_anchor_hold_flag": old_known_ea,
            "planned_ea_exit_false_positive_corrected": planned_exit_false_positive,
            "official_currently_in_early_access": yes(o.get("official_is_early_access_now")),
            "official_release_from_early_access_ts": int(o["official_release_from_early_access_ts"]) if o.get("official_release_from_early_access_ts") else None,
            "official_anchor_raw_receipt": o.get("raw_metadata_receipt") or None,
            "source_early_access_flag": base.get("source_earlyAccess") or None,
            "source_historical_price_usd": number(base.get("source_current_price_usd")),
            "source_historical_price_positive": paid,
            "historical_price_current_free_conflict": yes(o.get("historical_price_current_free_or_zero_conflict")),
            "provider_first_date": base.get("source_firstReleaseDate_utc_date") or None,
            "provider_full_date": base.get("source_full_releaseDate_utc_date") or None,
            "official_date_equals_provider_first_date": day == base.get("source_firstReleaseDate_utc_date") if day else None,
            "provider_first_vs_full_date_conflict": base.get("source_firstReleaseDate_utc_date") != base.get("source_full_releaseDate_utc_date"),
            "conditional_target_available": available,
            "auxiliary_interval_analysis_candidate": not reasons,
            "disposition_reasons": "|".join(reasons) if reasons else "eligible_for_declared_interval_scenario",
            "strict_original_training_ready": False,
            "in_original_pilot38": yes(base.get("in_original_pilot38")),
            "history_observation_count": len(history),
            "source_commit": base["source_commit"],
            "source_url": base["source_url"],
        }
        for endpoint in ("d7", "d60"):
            for side in ("left", "right"):
                for key in ("timestamp", "sales_estimate", "source_file", "source_row"):
                    field = f"{endpoint}_{side}_{key}"
                    row[field] = h.get(field) or None
        # Enclose all UTC target-day times after converting to any fixed or
        # date-specific civil UTC offset in [-12,+14] hours. This is a declared
        # broader scenario; it does not identify the undocumented source clock.
        env = {}
        if day and history:
            times = [x[0] for x in history]
            epoch_day = dt.datetime.fromisoformat(day)
            for endpoint, offset in (("d7", 6), ("d60", 59)):
                earliest = epoch_day + dt.timedelta(days=offset, hours=-12)
                latest_exclusive = epoch_day + dt.timedelta(days=offset + 1, hours=14)
                li = bisect.bisect_left(times, earliest) - 1
                ri = bisect.bisect_left(times, latest_exclusive)
                if li >= 0 and ri < len(history):
                    env[endpoint] = (history[li], history[ri])
                    row[f"tz_envelope_{endpoint}_left_timestamp"] = str(history[li][0])
                    row[f"tz_envelope_{endpoint}_right_timestamp"] = str(history[ri][0])
                    row[f"tz_envelope_{endpoint}_left_value"] = history[li][1]
                    row[f"tz_envelope_{endpoint}_right_value"] = history[ri][1]
        for endpoint in ("d7", "d60"):
            for key in ("left_timestamp", "right_timestamp", "left_value", "right_value"):
                row.setdefault(f"tz_envelope_{endpoint}_{key}", None)
        env_ok = False
        env_lo = env_hi = None
        if "d7" in env and "d60" in env:
            left = env["d7"][0][0]
            right = env["d60"][1][0]
            selected = [x[1] for x in history if left <= x[0] <= right]
            env_ok = all(b >= a for a, b in zip(selected, selected[1:]))
            if env_ok:
                env_lo = max(0.0, env["d60"][0][1] - env["d7"][1][1])
                env_hi = env["d60"][1][1] - env["d7"][0][1]
                env_ok = env_hi >= env_lo
        row.update({
            "tz_envelope_lower": env_lo if env_ok else None,
            "tz_envelope_upper": env_hi if env_ok else None,
            "tz_envelope_available": env_ok,
            "tz_envelope_assumption": "history source clock has UTC offset within [-12,+14] hours at each observation; monotone cumulative estimate",
            "tz_envelope_analysis_candidate": bool(env_ok and paid and is_game and not known_ea),
            "provider_precision_lower": number(p.get("conditional_interval_lower")),
            "provider_precision_upper": number(p.get("conditional_interval_upper")),
            "provider_precision_anchor_center": p.get("anchor_date") or None,
            "provider_precision_anchor_earliest": p.get("anchor_date_earliest_utc_under_rounding_assumption") or None,
            "provider_precision_anchor_latest": p.get("anchor_date_latest_utc_under_rounding_assumption") or None,
            "provider_precision_available": yes(p.get("interval_usable_under_monotone_calendar_proxy_assumption")),
            "provider_precision_same_review_center_date": bool(day and day == p.get("anchor_date")),
        })
        if available and env_ok:
            assert env_lo <= lower <= upper <= env_hi, aid
        output.append(row)
    assert len(output) == 15161
    assert len({r["app_id"] for r in output}) == len(output)
    dumpcsv(OUT / "all_history_game_targets.csv", output)
    # Explicit schema order is shared by every row. No missing field is zero.
    pq.write_table(pa.Table.from_pylist(output), OUT / "all_history_game_targets.parquet", compression="zstd")
    eligible = [r for r in output if r["auxiliary_interval_analysis_candidate"]]
    dumpcsv(OUT / "official_utc_interval_candidates.csv", eligible)
    summary = {
        "all_history_games": len(output),
        "official_utc_conditional_interval_available_all_types_prices": sum(r["conditional_target_available"] for r in output),
        "official_utc_paid_base_game_no_known_ea_anchor_issue": len(eligible),
        "official_utc_candidates_each_bracket_at_most35d": sum(r["brackets_each_at_most35_days"] for r in eligible),
        "civil_timezone_envelope_analysis_candidates": sum(r["tz_envelope_analysis_candidate"] for r in output),
        "official_candidates_with_civil_timezone_envelope": sum(r["tz_envelope_available"] for r in eligible),
        "official_candidates_provider_first_date_disagreement": sum(r["official_date_equals_provider_first_date"] is False for r in eligible),
        "planned_ea_exit_false_positive_flags_corrected": sum(r["planned_ea_exit_false_positive_corrected"] for r in output),
        "corrected_planned_ea_exit_games_entering_interval_analysis": sum(r["planned_ea_exit_false_positive_corrected"] for r in eligible),
        "strict_original_training_ready": 0,
        "new_exact_original_endpoints": 0,
        "disposition_counts": dict(collections.Counter(r["disposition_reasons"] for r in output)),
        "input_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (SRC, OBS, OFFICIAL)},
        "notes": ["Every one of the 15,161 history-frame appids is retained.",
                  "Targets remain conditional third-party-estimate intervals, never actual net-sales point values.",
                  "Do not combine provider-precision targets with official-date reviews unless explicitly aligned.",
                  "Civil-time-zone envelope includes the UTC-assumption interval whenever both exist.",
                  "Official date disagreement is diagnostic and does not by itself exclude a game."],
    }
    (OUT / "target_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
