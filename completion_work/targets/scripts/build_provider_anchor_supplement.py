"""Build separate provider-date scenarios for held games in the 15,161 frame.

No official main-table rows are modified. The provider dates are assumptions,
not verified initial paid release dates. Every date allowed by the printed-unit
guard is explicitly retained; different windows of one app are never treated as
different games. This script makes no network requests.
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
OUT = ROOT / "completion_work/targets/provider_anchor_supplement"
SOURCE = ROOT / "completion_work/targets/all_history_game_targets.csv"
BRACKETS = ROOT / "fullscale_work/new_history/outputs/nicokuo_calendar_endpoint_brackets.csv"
OBS = ROOT / "fullscale_work/new_history/outputs/nicokuo_monthly_observations.parquet"
sys.path.insert(0, str(ROOT / "fullscale_work/launch/deps"))
import pyarrow.parquet as pq


def yes(value):
    return str(value).lower() in ("true", "1", "1.0")


def csvrows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def savecsv(path, data):
    fields = list(dict.fromkeys(key for row in data for key in row))
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(data)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def target_for_date(date, seq):
    times = [x[0] for x in seq]
    endpoints = {}
    result = {}
    for endpoint, offset in (("d7", 6), ("d60", 59)):
        day = date + dt.timedelta(days=offset)
        begin = dt.datetime.combine(day, dt.time.min)
        end = begin + dt.timedelta(days=1)
        li, ri = bisect.bisect_left(times, begin) - 1, bisect.bisect_left(times, end)
        result["day7_date" if endpoint == "d7" else "day60_date"] = day.isoformat()
        result[endpoint + "_bracket_width_days"] = None
        for side, i, valid in (("left", li, li >= 0), ("right", ri, ri < len(seq))):
            value = seq[i] if valid else None
            for key, item in zip(("timestamp", "sales_estimate", "source_file", "source_row"), value or [None] * 4):
                result[f"{endpoint}_{side}_{key}"] = str(item) if key == "timestamp" and item else item
        if li >= 0 and ri < len(seq):
            endpoints[endpoint] = (seq[li], seq[ri])
            result[endpoint + "_bracket_width_days"] = (seq[ri][0] - seq[li][0]).total_seconds() / 86400
    usable = len(endpoints) == 2
    declines = None
    if usable:
        outer_left, outer_right = endpoints["d7"][0][0], endpoints["d60"][1][0]
        selected = [x[1] for x in seq if outer_left <= x[0] <= outer_right]
        declines = sum(b < a for a, b in zip(selected, selected[1:]))
        usable = not declines
    lower = upper = None
    if usable:
        lower = max(0, endpoints["d60"][0][1] - endpoints["d7"][1][1])
        upper = endpoints["d60"][1][1] - endpoints["d7"][0][1]
        usable = upper >= lower
    result.update({
        "conditional_target_available": bool(usable),
        "target_lower": lower if usable else None,
        "target_upper": upper if usable else None,
        "target_width": upper - lower if usable else None,
        "declines_between_outer_brackets": declines,
        "brackets_each_at_most35_days": bool(usable and max(result["d7_bracket_width_days"], result["d60_bracket_width_days"]) <= 35),
        "label_bracket_available_time": max(result["d7_right_timestamp"], result["d60_right_timestamp"]) + "+00:00" if usable else None,
        "target_unavailable_reason": "" if usable else ("observed_decline_between_outer_brackets" if declines else "missing_endpoint_bracket"),
    })
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    all_rows = csvrows(SOURCE)
    held = [r for r in all_rows if yes(r["official_known_ea_exit_without_earlier_anchor"])]
    guard = {int(r["app_id"]): r for r in csvrows(BRACKETS)
             if r["anchor_kind"] == "provider_firstReleaseDate_precision_guard" and r["endpoint_convention"] == "inclusive_calendar"}
    ids = {int(r["app_id"]) for r in held}
    curves = collections.defaultdict(list)
    for r in pq.read_table(OBS).to_pylist():
        if int(r["app_id"]) in ids:
            curves[int(r["app_id"])].append((dt.datetime.fromisoformat(r["observed_at_naive"]),
                int(r["cumulative_copies_estimate"]), r["source_file"], int(r["source_row"])))
    for seq in curves.values():
        seq.sort()
    statuses, windows, collection = [], [], []
    centers, earliest, latest = [], [], []
    for row in held:
        aid = int(row["app_id"])
        g = guard.get(aid, {})
        initial_reasons = []
        if not yes(row["official_is_game"]): initial_reasons.append("official_type_not_base_game")
        if not yes(row["source_historical_price_positive"]): initial_reasons.append("positive_historical_price_not_observed")
        if not row["provider_first_date"]: initial_reasons.append("provider_first_date_missing")
        if not g.get("anchor_date_earliest_utc_under_rounding_assumption"): initial_reasons.append("provider_precision_range_missing")
        status = {"app_id": aid, "name": row["name"], "official_launch_date_utc": row["launch_date_utc"],
            "provider_first_date": row["provider_first_date"], "provider_full_date": row["provider_full_date"],
            "original_official_hold_preserved": True, "official_main_table_modified": False,
            "date_windows": 0, "target_available_windows": 0, "collect_all_precision_windows": False,
            "provider_initial_sensitivity_candidate": False, "disposition_reasons": "|".join(initial_reasons)}
        if initial_reasons:
            statuses.append(status)
            continue
        low = dt.date.fromisoformat(g["anchor_date_earliest_utc_under_rounding_assumption"])
        high = dt.date.fromisoformat(g["anchor_date_latest_utc_under_rounding_assumption"])
        center = dt.date.fromisoformat(g["anchor_date"])
        official = dt.date.fromisoformat(row["launch_date_utc"])
        full = dt.date.fromisoformat(row["provider_full_date"]) if row["provider_full_date"] else None
        assert low <= center <= high
        # A provider date must move the window before the known >week earlier
        # access conflict. Date order within provider metadata must be coherent.
        exclusion = []
        if center >= official: exclusion.append("provider_date_not_earlier_than_held_official_date")
        elif (official - high).days <= 7: exclusion.append("date_difference_does_not_resolve_known_more_than_week_early_access")
        if full is not None and center > full: exclusion.append("provider_first_after_full_date_chronology_conflict")
        if not yes(row["provider_precision_available"]): exclusion.append("whole_provider_precision_range_has_no_valid_target_envelope")
        candidate = not exclusion
        app_windows = []
        for i in range((high - low).days + 1):
            date = low + dt.timedelta(days=i)
            start = int(dt.datetime.combine(date, dt.time.min, tzinfo=dt.timezone.utc).timestamp())
            labels = [name for name, anchor in (("center", center), ("earliest", low), ("latest", high)) if date == anchor]
            item = {"app_id": aid, "name": row["name"], "window_id": f"providerfirst_{aid}_{date:%Y%m%d}",
                "anchor_date_utc": date.isoformat(), "scenario_anchor_date": date.isoformat(),
                "launch_date_utc": date.isoformat(), "launch_ts": start,
                "window_start": start, "window_end": start + 604799,
                "window_protocol_id": "provider_firstReleaseDate_utc_calendar_day1_to_day7_v1",
                "review_window_protocol_id": "provider_firstReleaseDate_utc_calendar_day1_to_day7_v1",
                "date_scenario_labels": "|".join(labels) if labels else "interior_precision_date",
                "official_launch_date_utc": row["launch_date_utc"],
                "provider_first_date": row["provider_first_date"], "provider_full_date": row["provider_full_date"],
                "provider_precision_anchor_center": center.isoformat(),
                "provider_precision_anchor_earliest": low.isoformat(), "provider_precision_anchor_latest": high.isoformat(),
                "provider_printed_quantum_ms": g["source_printed_quantum_ms"],
                "provider_anchor_numeric_source": g["anchor_numeric_source"],
                "provider_anchor_source_precision": g["anchor_source_precision"],
                "provider_rounding_guard_assumption": g["rounding_guard_assumption"],
                "provider_precision_range_available": yes(row["provider_precision_available"]),
                "provider_first_after_full_date_conflict": bool(full and center > full),
                "official_minus_provider_center_days": (official - center).days,
                "official_minus_provider_latest_days": (official - high).days,
                "provider_initial_sensitivity_candidate": candidate,
                "provider_sensitivity_exclusion_reasons": "|".join(exclusion),
                "provider_anchor_is_official": False, "first_paid_launch_verified": False,
                "official_known_ea_exit_without_earlier_anchor": True,
                "auxiliary_interval_analysis_candidate": False,
                "source_early_access_flag": row["source_early_access_flag"],
                "official_currently_in_early_access": row["official_currently_in_early_access"],
                "official_is_game": yes(row["official_is_game"]),
                "source_historical_price_positive": yes(row["source_historical_price_positive"]),
                "source_historical_price_usd": row["source_historical_price_usd"],
                "source_commit": row["source_commit"], "source_url": row["source_url"],
                "source_guard_file": str(BRACKETS.relative_to(ROOT)),
                "source_observations_file": str(OBS.relative_to(ROOT)),
                "target_metric": "conditional_increment_in_third_party_cumulative_copies_estimate",
                "target_definition": "C(day60_end)-C(day7_end); provider hypothetical UTC release date is day1",
                "history_clock_assumption": "source naive observation times treated as UTC",
                "history_monotonicity_assumed_between_points": True,
                "target_point_observed": False, "independent_actual_sales": False,
                "net_refunds_verified": False, "strict_original_training_ready": False,
                "source_actually_available_then": False,
            }
            item.update(target_for_date(date, curves[aid]))
            if candidate: assert item["conditional_target_available"]
            app_windows.append(item)
        has_target = any(r["conditional_target_available"] for r in app_windows)
        if not has_target: exclusion.append("no_target_available_at_any_allowed_date")
        for item in app_windows:
            item["collection_requested"] = has_target
        windows.extend(app_windows)
        if has_target:
            collection.extend(app_windows)
            centers.append(next(r for r in app_windows if r["anchor_date_utc"] == center.isoformat()))
            earliest.append(app_windows[0])
            latest.append(app_windows[-1])
        status.update({"provider_precision_anchor_earliest": low.isoformat(), "provider_precision_anchor_latest": high.isoformat(),
            "date_windows": len(app_windows), "target_available_windows": sum(r["conditional_target_available"] for r in app_windows),
            "collect_all_precision_windows": has_target, "provider_initial_sensitivity_candidate": candidate,
            "disposition_reasons": "|".join(exclusion) if exclusion else "eligible_only_for_declared_provider_anchor_sensitivity"})
        statuses.append(status)
    assert len(statuses) == 112
    assert len({r["window_id"] for r in windows}) == len(windows)
    savecsv(OUT / "all_held112_dispositions.csv", statuses)
    savecsv(OUT / "provider_all_date_target_states.csv", windows)
    savecsv(OUT / "provider_supplement_windows.csv", collection)
    for name, records in (("center", centers), ("earliest", earliest), ("latest", latest)):
        assert len(records) == len({r["app_id"] for r in records})
        savecsv(OUT / f"provider_{name}_targets_all.csv", records)
        savecsv(OUT / f"provider_{name}_targets_analysis.csv", [r for r in records if r["provider_initial_sensitivity_candidate"]])
    preferred = [r for r in centers if r["provider_initial_sensitivity_candidate"]]
    summary = {"built_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "held_games_dispositioned": len(statuses), "paid_base_games_with_provider_date_range": len({r["app_id"] for r in windows}),
        "all_date_states": len(windows), "collection_games": len(centers), "collection_windows": len(collection),
        "conditional_target_available_windows": sum(r["conditional_target_available"] for r in collection),
        "preferred_provider_sensitivity_games_per_scenario": len(preferred),
        "explicit_date_scenarios": ["center", "earliest", "latest"],
        "original_official_main_table_modified": False,
        "new_independent_actual_sales": 0, "new_strict_original_exact_targets": 0,
        "precision_range_is_verified_error_bound": False,
        "main_merge_instruction": "append one row per distinct app for each prespecified date scenario; retain main calendar test/validation cuts; join features by app_id AND window_id AND boundaries; never stack dates as independent games",
        "excluded_from_analysis_but_collected": [{k: r[k] for k in ("app_id", "name", "provider_sensitivity_exclusion_reasons")} for r in centers if not r["provider_initial_sensitivity_candidate"]],
        "not_collected_no_target_all_dates": [{k: r[k] for k in ("app_id", "name", "disposition_reasons")} for r in statuses if r["date_windows"] and not r["collect_all_precision_windows"]],
        "source_sha256": {str(p.relative_to(ROOT)): sha(p) for p in (SOURCE, BRACKETS, OBS)},
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    manifest = [{"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)}
                for p in sorted(OUT.glob("*")) if p.is_file() and p.name != "manifest.json"]
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
