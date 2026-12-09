"""Check the research targets directly against raw source rows and Steam receipts."""
from __future__ import annotations
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "fullscale_work/new_history/nicokuo"
OFFICIAL_RAW = ROOT / "fullscale_work/launch/history_frame_official_anchors"


def yes(x):
    return x == "True"


def main():
    target_path = OUT / "all_history_game_targets.csv"
    with target_path.open(encoding="utf-8", newline="") as f:
        targets = list(csv.DictReader(f))
    requirements = {}
    qa_errors = []
    refs = 0
    for r in targets:
        for endpoint in ("d7", "d60"):
            for side in ("left", "right"):
                prefix = f"{endpoint}_{side}"
                if not r[prefix + "_source_file"]:
                    continue
                key = (r[prefix + "_source_file"], int(r[prefix + "_source_row"]))
                expected = (r["app_id"], r[prefix + "_timestamp"], float(r[prefix + "_sales_estimate"]))
                if key in requirements and requirements[key] != expected:
                    qa_errors.append(("conflicting_references", key))
                requirements[key] = expected
                refs += 1
        if yes(r["conditional_target_available"]):
            lower, upper = float(r["target_lower"]), float(r["target_upper"])
            if not (0 <= lower <= upper):
                qa_errors.append(("invalid_target_range", r["app_id"]))
            if yes(r["tz_envelope_available"]) and not (float(r["tz_envelope_lower"]) <= lower <= upper <= float(r["tz_envelope_upper"])):
                qa_errors.append(("clock_envelope_does_not_enclose_utc", r["app_id"]))
    seen = set()
    for relative in sorted({key[0] for key in requirements}):
        with (SOURCE / relative).open(encoding="utf-8-sig", newline="") as f:
            for row_no, raw in enumerate(csv.DictReader(f), start=2):
                key = (relative, row_no)
                if key not in requirements:
                    continue
                expect = requirements[key]
                got = (raw["steamId"], raw["firstTimeStamp"], float(raw["firstSales"]))
                if got != expect:
                    qa_errors.append(("raw_source_value_mismatch", key, expect, got))
                seen.add(key)
    if len(seen) != len(requirements):
        qa_errors.append(("unresolved_raw_source_rows", len(requirements) - len(seen)))
    fixed = [r for r in targets if yes(r["planned_ea_exit_false_positive_corrected"])]
    raw_cache = {}
    fixed_details = []
    for r in fixed:
        name = r["official_anchor_raw_receipt"]
        if name not in raw_cache:
            raw_cache[name] = json.loads((OFFICIAL_RAW / name).read_text())
        raw = raw_cache[name]
        items = raw["response"]["response"]["store_items"]
        matching = [x for x in items if str(x.get("appid")) == r["app_id"]]
        matches = [x for x in matching if (x.get("release") or {}).get("is_early_access") is True
                   and (x.get("release") or {}).get("steam_release_date") == int(r["canonical_launch_ts"])
                   and (x.get("release") or {}).get("release_from_early_access_date", 0) > int(r["canonical_launch_ts"])]
        if not matches:
            qa_errors.append(("ea_correction_not_supported_by_raw_receipt", r["app_id"]))
        fixed_details.append({"app_id": r["app_id"], "name": r["name"],
                              "initial_steam_utc_date": r["launch_date_utc"],
                              "release_from_early_access_ts": r["official_release_from_early_access_ts"],
                              "raw_receipt": name,
                              "raw_sha256": hashlib.sha256((OFFICIAL_RAW / name).read_bytes()).hexdigest(),
                              "interval_candidate_after_fix": r["auxiliary_interval_analysis_candidate"]})
    with (OUT / "ea_false_positive_corrections.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fixed_details[0])); w.writeheader(); w.writerows(fixed_details)
    result = {"status": "PASS" if not qa_errors else "FAIL", "target_rows": len(targets),
              "unique_appids": len({r["app_id"] for r in targets}),
              "endpoint_reference_count": refs, "distinct_raw_source_rows_verified": len(seen),
              "planned_ea_exit_flags_checked_against_official_raw_json": len(fixed),
              "corrected_ea_games_with_usable_interval": sum(yes(r["auxiliary_interval_analysis_candidate"]) for r in fixed),
              "errors": qa_errors,
              "target_csv_sha256": hashlib.sha256(target_path.read_bytes()).hexdigest()}
    (OUT / "target_provenance_qa.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    assert not qa_errors, qa_errors[:3]


if __name__ == "__main__":
    main()
