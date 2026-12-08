"""Build one row per Steam title from the frozen sales archive and Steam release records."""

import argparse
import csv
import hashlib
import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE = DATA / "source"
ARCHIVE = SOURCE / "kilgor-7c2c7ff.zip"
COMMIT = "7c2c7ff077bcaf4554b5b44f1673b1f939c45159"
ARCHIVE_URL = f"https://codeload.github.com/kilgor/Steam-game-data-collection-and-processing-pt1/zip/{COMMIT}"
ARCHIVE_SHA256 = "f3ad35c112def0a2b01781ad6842f087f02affdb86200b7570c8112cf40ad28f"
STORE = SOURCE / "store-release.json"
STORE_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
# The current store metadata lists version 1.0 for these two earlier Steam launches.
EARLIER_LAUNCHES = {
    427410: (date(2024, 5, 2), "Deep Field Games launch announcement"),
    2012510: (date(2024, 7, 30), "Stormgate paid preview per developer FAQ"),
}


def read_csv(archive, member):
    with archive.open(member) as stream:
        return list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")))


def calendar_date(seconds):
    return datetime.fromtimestamp(seconds, tz=timezone.utc).date()


def get_series(archive, folder, filename):
    records = read_csv(archive, folder + "/" + filename)
    if len(records) != 1:
        raise ValueError(f"Expected one time series in {folder}/{filename}")
    series = {}
    for key, value in records[0].items():
        day = datetime.strptime(key[:15], "%a %b %d %Y").date()
        if day in series:
            raise ValueError(f"Repeated date in {folder}/{filename}: {day}")
        series[day] = float(value) if value else None
    return series


def collect_store(appids):
    items = []
    for start in range(0, len(appids), 25):
        batch = appids[start:start + 25]
        query = {"ids": [{"appid": app} for app in batch],
                 "context": {"language": "english", "country_code": "US", "steam_realm": 1},
                 "data_request": {"include_release": True}}
        response = requests.get(STORE_URL, params={"input_json": json.dumps(query)}, timeout=30)
        response.raise_for_status()
        rows = response.json()["response"]["store_items"]
        if {row.get("appid", row.get("id")) for row in rows} != set(batch):
            raise ValueError("Steam returned a different game set than requested")
        items.extend({"appid": row.get("appid", row.get("id")), "name": row.get("name"),
                      "success": row.get("success"), "release": row.get("release", {})} for row in rows)
    snapshot = {"fetched_utc": datetime.now(timezone.utc).isoformat(), "source": STORE_URL, "items": items}
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STORE)


def prepare(fetch=False):
    SOURCE.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists() and fetch:
        response = requests.get(ARCHIVE_URL, timeout=60)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != ARCHIVE_SHA256:
            raise ValueError("Source ZIP checksum mismatch")
        ARCHIVE.write_bytes(response.content)
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Source ZIP checksum mismatch")

    with zipfile.ZipFile(ARCHIVE) as archive:
        folders = [path.rsplit("/", 1)[0] for path in archive.namelist() if path.endswith("/copies sold.csv")]
        info = {folder: read_csv(archive, folder + "/overview.csv")[0] for folder in folders}
        appids = sorted({int(row["steam Id"]) for row in info.values()})
        if fetch and not STORE.exists():
            collect_store(appids)
        store = {row["appid"]: row["release"] for row in json.loads(STORE.read_text())["items"]}
        catalog = {}
        for path in archive.namelist():
            if "/150 best games list/" in path and path.endswith(".csv"):
                for row in read_csv(archive, path):
                    appid = int(row["steamId"])
                    day = calendar_date(int(row["firstReleaseDate"]) / 1000)
                    if appid in catalog and catalog[appid] != day:
                        raise ValueError(f"Conflicting catalog dates for {appid}")
                    catalog[appid] = day

        output = {}
        disclosure_checks = []
        disclosed = pd.read_csv(DATA / "publisher_disclosures.csv")
        for folder, overview in info.items():
            appid = int(overview["steam Id"])
            catalog_day = catalog.get(appid)
            steam = store[appid]
            steam_dates = [calendar_date(steam[key]) for key in ("original_steam_release_date", "steam_release_date") if steam.get(key)]
            steam_day = min(steam_dates, default=None)
            if steam_day is None and catalog_day is None:
                raise ValueError(f"No release date for {appid}")
            if appid in EARLIER_LAUNCHES:
                launch, origin = EARLIER_LAUNCHES[appid]
                if launch != catalog_day:
                    raise ValueError(f"Developer and archive launch dates disagree for {appid}")
            else:
                launch = steam_day or catalog_day
                origin = "Steam original/release UTC" if steam_day else "historical catalog"

            day7, day60 = launch + timedelta(days=6), launch + timedelta(days=59)
            sales = get_series(archive, folder, "copies sold.csv")
            counts = get_series(archive, folder, "review.csv")
            scores = get_series(archive, folder, "positive reviews.csv")
            units7, units60 = sales.get(day7), sales.get(day60)
            delta = units60 - units7 if units60 is not None and units7 is not None else None
            price = float(overview["price"])
            if price <= 0:
                status = "free in archive"
            elif delta is None:
                status = "missing sales endpoint"
            elif delta < 0:
                status = "negative estimate revision"
            elif not counts.get(day7) or scores.get(day7) is None:
                status = "missing day-7 rating"
            else:
                status = "eligible"
            row = dict(app_id=appid, name=overview["title"].strip(), archive_price_usd=price,
                       release_day=launch.isoformat(), release_source=origin,
                       catalog_day=catalog_day, steam_day=steam_day, day7=day7, day60=day60,
                       estimated_d7=units7, estimated_d60=units60, estimated_d8_60=delta,
                       archive_reviews_before=counts.get(launch - timedelta(days=1)),
                       archive_reviews_d7=counts.get(day7), archive_approval_pct_d7=scores.get(day7),
                       status=status)
            if appid in output and row != output[appid]:
                raise ValueError(f"Conflicting duplicate archive folders for {appid}")
            if appid not in output:
                for entry in disclosed[disclosed.app_id == appid].to_dict("records"):
                    report_day = date.fromisoformat(entry["report_date"])
                    reference_day = date.fromisoformat(entry["comparison_date"])
                    disclosure_checks.append(dict(**entry, name=row["name"], release_day=launch,
                                                  release_day_number=(report_day - launch).days + 1,
                                                  same_day_archive_estimate=sales.get(report_day),
                                                  comparison_day_number=(reference_day - launch).days + 1,
                                                  comparison_date_archive_estimate=sales.get(reference_day)))
            output[appid] = row
    frame = pd.DataFrame(output.values()).sort_values(["release_day", "app_id"])
    frame.to_csv(DATA / "games.csv", index=False)
    if len(disclosure_checks) != len(disclosed):
        raise ValueError("Unmatched publisher disclosure")
    (ROOT / "results").mkdir(exist_ok=True)
    pd.DataFrame(disclosure_checks).to_csv(ROOT / "results" / "publisher_check.csv", index=False, encoding="utf-8-sig")
    print(f"{len(folders)} source folders, {len(frame)} unique games")
    print(frame.status.value_counts().to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Retrieve missing public archive and Steam launch metadata")
    prepare(parser.parse_args().fetch)
