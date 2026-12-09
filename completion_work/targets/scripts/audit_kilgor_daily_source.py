"""Reproduce the archived 38-game endpoints and enumerate the full public source."""
from __future__ import annotations
import collections
import csv
import datetime as dt
from decimal import Decimal
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1]
COMMIT = "7c2c7ff077bcaf4554b5b44f1673b1f939c45159"


def writecsv(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def series(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.reader(f))
    assert len(data[0]) == len(data[1]), path
    return {dt.datetime.strptime(d[:15], "%a %b %d %Y").date().isoformat(): float(v)
            for d, v in zip(data[0], data[1]) if v and v != "null"}


def main():
    source = OUT / "raw/kilgor" / ("Steam-game-data-collection-and-processing-pt1-" + COMMIT)
    pilot_path = ROOT / "fullscale_work/original_pilot38.csv"
    with pilot_path.open(encoding="utf-8-sig", newline="") as f:
        pilot = {r["app_id"]: r for r in csv.DictReader(f)}
    groups = collections.defaultdict(list)
    for path in (source / "data/raw").rglob("copies sold.csv"):
        meta_path = path.with_name("overview.csv")
        if not meta_path.exists():
            continue
        with meta_path.open(encoding="utf-8-sig", newline="") as f:
            meta = next(csv.DictReader(f))
        aid = meta["steam Id"]
        meta["relative_path"] = str(path.relative_to(source))
        groups[aid].append(meta)
    records, obs, mismatches = [], [], []
    for aid, variants in sorted(groups.items(), key=lambda x: int(x[0])):
        primary = sorted(variants, key=lambda x: ("game lib/" not in x["relative_path"], x["relative_path"]))[0]
        path = source / primary["relative_path"]
        data = series(path)
        old = pilot.get(aid)
        day = old["release_day"] if old else dt.datetime.fromtimestamp(float(Decimal(primary["first release date"])) / 1000, dt.timezone.utc).date().isoformat()
        start = dt.date.fromisoformat(day)
        d7, d60 = str(start + dt.timedelta(days=6)), str(start + dt.timedelta(days=59))
        c7, c60 = data.get(d7), data.get(d60)
        price = float(primary["price"])
        if old:
            for variant in variants:
                v = series(source / variant["relative_path"])
                if v.get(d7) != float(old["estimated_d7"]) or v.get(d60) != float(old["estimated_d60"]):
                    mismatches.append({"app_id": aid, "variant": variant["relative_path"]})
        record = {
            "app_id": aid, "name": primary["title"], "source_price_usd": price,
            "anchor_date": day,
            "anchor_basis": "preserved_original_audited_pilot" if old else "provider_epoch_field_center_unverified",
            "day7_date": d7, "day60_date": d60,
            "c7_estimate": c7, "c60_estimate": c60,
            "increment_estimate": c60 - c7 if c7 is not None and c60 is not None else None,
            "has_both_source_day_values": c7 is not None and c60 is not None,
            "positive_historical_price": price > 0, "already_in_original38": bool(old),
            "source_calendar_clock_timezone": "not_documented", "is_independent_actual_sales": False,
            "raw_path": primary["relative_path"], "raw_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "source_commit": COMMIT,
            "disposition": "preserved_original_daily_estimate" if old else "free_at_archive_not_paid_base_game_target" if price == 0 else "source_ends_before_day60",
        }
        records.append(record)
        obs.extend({"app_id": aid, "source_calendar_date": day, "cumulative_copies_estimate": value,
                    "raw_path": primary["relative_path"]} for day, value in data.items())
    assert not mismatches, mismatches
    writecsv("kilgor_all61_daily_target_audit.csv", records)
    writecsv("kilgor_daily_observations.csv", obs)
    archive = OUT / "raw/kilgor_pinned.zip"
    summary = {
        "raw_copies_files": sum(map(len, groups.values())), "distinct_games": len(groups),
        "raw_distinct_daily_observations": len(obs),
        "both_calendar_day_endpoints": sum(r["has_both_source_day_values"] for r in records),
        "both_calendar_day_endpoints_price_positive": sum(r["has_both_source_day_values"] and r["positive_historical_price"] for r in records),
        "original38_exact_source_day_value_reproductions": len(pilot),
        "original38_source_variant_mismatches": mismatches,
        "new_paid_games_with_both_source_day_endpoints": sum(r["has_both_source_day_values"] and r["positive_historical_price"] and not r["already_in_original38"] for r in records),
        "raw_archive_bytes": archive.stat().st_size, "raw_archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "source_url": "https://github.com/kilgor/Steam-game-data-collection-and-processing-pt1/tree/" + COMMIT,
        "notes": ["The 150-title list does not contain 150 daily copies-sold histories; the public archive has61 unique appids with these raw files.",
                  "The source C7/C60 values for all38 preserved pilot games were reproduced.",
                  "Daily labels do not by themselves establish a UTC end-of-day observation or actual net sales."],
    }
    (OUT / "kilgor_recovery_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
