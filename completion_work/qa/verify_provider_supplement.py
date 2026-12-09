"""Independent direct raw-row and window coverage verification for supplement."""
from pathlib import Path
import collections
import csv
import datetime as dt
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "completion_work/targets/provider_anchor_supplement"
RAW = ROOT / "fullscale_work/new_history/nicokuo"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


rows = read(OUT / "provider_all_date_target_states.csv")
queue = read(OUT / "provider_supplement_windows.csv")
reference, errors = {}, []
references = 0
groups = collections.defaultdict(list)
for row in rows:
    groups[row["app_id"]].append(row)
    start = dt.datetime.fromisoformat(row["anchor_date_utc"]).replace(tzinfo=dt.timezone.utc)
    if int(row["window_start"]) != int(start.timestamp()) or int(row["window_end"]) != int(start.timestamp()) + 604799:
        errors.append(["window_boundary_mismatch", row["window_id"]])
    for endpoint, offset in (("d7", 6), ("d60", 59)):
        target_date = (start + dt.timedelta(days=offset)).date()
        if row["day7_date" if endpoint == "d7" else "day60_date"] != target_date.isoformat():
            errors.append(["endpoint_calendar_mismatch", row["window_id"], endpoint])
        for side in ("left", "right"):
            prefix = endpoint + "_" + side
            if not row[prefix + "_source_file"]:
                continue
            key = (row[prefix + "_source_file"], int(row[prefix + "_source_row"]))
            value = (row["app_id"], row[prefix + "_timestamp"], float(row[prefix + "_sales_estimate"]))
            if key in reference and reference[key] != value:
                errors.append(["reference_conflict", key])
            reference[key] = value
            references += 1
    if row["conditional_target_available"] == "True":
        a = max(0, float(row["d60_left_sales_estimate"]) - float(row["d7_right_sales_estimate"]))
        b = float(row["d60_right_sales_estimate"]) - float(row["d7_left_sales_estimate"])
        if float(row["target_lower"]) != a or float(row["target_upper"]) != b or a > b:
            errors.append(["target_arithmetic_mismatch", row["window_id"]])
    if row["provider_anchor_is_official"] != "False" or row["first_paid_launch_verified"] != "False":
        errors.append(["unjustified_provider_upgrade", row["window_id"]])
for aid, group in groups.items():
    low = dt.date.fromisoformat(group[0]["provider_precision_anchor_earliest"])
    high = dt.date.fromisoformat(group[0]["provider_precision_anchor_latest"])
    expected = {(low + dt.timedelta(days=i)).isoformat() for i in range((high-low).days+1)}
    if expected != {r["anchor_date_utc"] for r in group}:
        errors.append(["precision_date_coverage_gap", aid])
seen = set()
for file in {key[0] for key in reference}:
    with (RAW / file).open(encoding="utf-8-sig", newline="") as f:
        for number, raw in enumerate(csv.DictReader(f), 2):
            key = (file, number)
            if key in reference:
                got = (raw["steamId"], raw["firstTimeStamp"], float(raw["firstSales"]))
                if got != reference[key]: errors.append(["raw_source_mismatch", key, reference[key], got])
                seen.add(key)
if len(seen) != len(reference): errors.append(["unresolved_raw_references", len(reference)-len(seen)])
official = read(ROOT / "completion_work/targets/official_utc_interval_candidates.csv")
official_ids = {r["app_id"] for r in official}
scenario_ids = None
for name in ("center", "earliest", "latest"):
    scenario = read(OUT / f"provider_{name}_targets_analysis.csv")
    ids = {r["app_id"] for r in scenario}
    if len(scenario) != len(ids) or ids & official_ids:
        errors.append(["duplicate_or_main_overlap", name])
    if scenario_ids is not None and ids != scenario_ids: errors.append(["date_scenario_game_set_mismatch", name])
    scenario_ids = ids
    if not all(r["conditional_target_available"] == "True" for r in scenario):
        errors.append(["analysis_includes_missing_target", name])
    if not all(r["window_id"] in {q["window_id"] for q in queue} for r in scenario):
        errors.append(["analysis_window_not_in_collection", name])
main_hash = hashlib.sha256((ROOT / "completion_work/targets/all_history_game_targets.csv").read_bytes()).hexdigest()
if main_hash != "534ad55b0773ef89507a560b96c16c60f0be4ce9c1ffa0f5f959f811a89b7f29":
    errors.append(["official_main_target_changed"])
result = {"status": "PASS" if not errors else "FAIL", "all_date_rows": len(rows),
    "date_range_games_checked": len(groups), "collection_windows": len(queue),
    "endpoint_references_checked": references, "distinct_raw_rows_verified": len(seen),
    "scenario_games_each": len(scenario_ids), "official_main_overlap": len(scenario_ids & official_ids),
    "official_main_target_sha256_unchanged": main_hash, "errors": errors}
(OUT / "provenance_qa.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
assert not errors
