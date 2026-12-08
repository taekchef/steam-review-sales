"""Rebuild the candidate register from the bundled snapshots; --refresh rechecks public Steam sources."""

import argparse
import csv
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as daytime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
INDEX_FILE = SOURCE / "game_census_2026-12-08.csv"
INDEX_SHA = "f1d6843dcbea7a7bb35e354694b7c1b1dcb9c0eb7cd4cefea4eb66f7cf4e8458"
STORE_API = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
REVIEWS_API = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
SNAPSHOT = SOURCE / "steam_lookup.json"
DATE_TEXT = r"([A-Z][a-z]{2,8} \d{1,2}, \d{4})"


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(name, rows):
    path = ROOT / name
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def iso_utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).date().isoformat() if epoch else ""


def relative_day(measured, launch):
    if not measured or not launch:
        return None
    return (date.fromisoformat(measured) - date.fromisoformat(launch)).days + 1


def date_text(text, label):
    match = re.search(label + r"\s*" + DATE_TEXT, text)
    if match:
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(match.group(1), fmt).date().isoformat()
            except ValueError:
                continue
    return ""


def fetch(url, **kwargs):
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=(8, 23), **kwargs)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            code = exc.response.status_code if exc.response is not None else None
            if attempt == 2 or (code is not None and 400 <= code < 500 and code != 429):
                raise
            retry = exc.response.headers.get("Retry-After", "0") if exc.response is not None else "0"
            time.sleep(max(2 ** attempt, int(retry) if retry.isdigit() else 0))


def short_error(exc):
    code = exc.response.status_code if isinstance(exc, requests.RequestException) and exc.response is not None else ""
    return (type(exc).__name__ + " " + str(code)).strip()


def catalog_batch(ids):
    args = {"ids": [{"appid": int(value)} for value in ids],
            "context": {"language": "english", "country_code": "US", "steam_realm": 1},
            "data_request": {"include_release": True}}
    out = {}
    try:
        result = fetch(STORE_API, params={"input_json": json.dumps(args)}).json()["response"]["store_items"]
        for item in result:
            app = str(item.get("appid", item.get("id")))
            if app in ids:
                out[app] = {"status": item.get("success"), "name": item.get("name", ""),
                            "release": item.get("release", {}), "error": ""}
        for app in ids:
            out.setdefault(app, {"error": "item absent from returned batch"})
    except (requests.RequestException, ValueError, KeyError) as exc:
        out = {app: {"error": short_error(exc)} for app in ids}
    return out


def store_page(app):
    url = f"https://store.steampowered.com/app/{app}/?l=english&cc=US"
    try:
        response = fetch(url)
        if urlsplit(response.url).path.split("/")[1:3] != ["app", app]:
            return {"error": "store redirected", "url": url}
        page = BeautifulSoup(response.content, "html.parser")
        text = page.get_text(" ", strip=True)
        release = date_text(text, r"(?<!Early Access )Release Date:")
        ea = date_text(text, "Early Access Release Date:")
        return {"url": url, "store_release": release, "store_early_access": ea,
                "error": "" if release or ea else "dates not displayed"}
    except (requests.RequestException, ValueError) as exc:
        return {"url": url, "error": short_error(exc)}


def prioritize(row):
    day = relative_day(row["units_sold_at"], row["release_date"])
    return 1 <= day <= 60 and row["pc_only"] == "true" or day in (7, 60)


def choose_launch(catalog, page):
    release = catalog.get("release", {})
    specific = [iso_utc(release.get(k)) for k in ("original_steam_release_date", "steam_release_date") if release.get(k)]
    api_first = min(specific, default="")
    early = page.get("store_early_access", "")
    if early and (not api_first or (date.fromisoformat(api_first) - date.fromisoformat(early)).days > 1):
        return early, "store_early_access_calendar"
    if api_first:
        return api_first, "earliest_available_steam_api_utc"
    if page.get("store_release"):
        return page["store_release"], "store_displayed_calendar"
    return "", "unavailable"


def count_reviews(app, start, end):
    args = {"appid": int(app), "filter": 1, "review_type": 0, "purchase_type": 0, "languages": ["all"],
            "date_range_start": int(start.timestamp()), "date_range_end": int(end.timestamp()) - 1,
            "num_per_page": 1}
    try:
        result = fetch(REVIEWS_API, params={"input_json": json.dumps(args)}).json()["response"]
        if "query_summary" not in result:
            raise ValueError("missing summary")
        summary = result["query_summary"]
        count = result.get("total_matching", 0)
        positive = summary.get("total_positive", 0)
        negative = summary.get("total_negative", 0)
        sample = result.get("reviews", [])
        if count != positive + negative or count != summary.get("total_reviews", 0) or bool(count) != bool(sample):
            return {"error": "index totals disagree"}
        if any(not (args["date_range_start"] <= r["timestamp_created"] <= args["date_range_end"] and
                    r["steam_purchase"] is True) for r in sample):
            return {"error": "sample date/purchase mismatch"}
        return {"indexed": count, "positive": positive, "negative": negative, "error": ""}
    except (requests.RequestException, ValueError, KeyError) as exc:
        return {"error": short_error(exc)}


def refresh(index):
    ids = [r["app_id"] for r in index]
    priority = [r["app_id"] for r in index if prioritize(r)]
    now = timestamp()
    with ThreadPoolExecutor(max_workers=3) as pool:
        batches = [ids[i:i + 25] for i in range(0, len(ids), 25)]
        catalog = {k: v for block in pool.map(catalog_batch, batches) for k, v in block.items()}
        print(f"Fetched {len(catalog)} catalogue results", flush=True)
        pages = dict(zip(priority, pool.map(store_page, priority)))
        print(f"Checked {len(pages)} priority store pages", flush=True)

        def review_pair(app):
            launch, _ = choose_launch(catalog[app], pages[app])
            if not launch:
                return {"week": {"error": "no verified date"}, "before": {"error": "no verified date"}}
            start = datetime.combine(date.fromisoformat(launch), daytime.min, timezone.utc)
            if start + timedelta(days=7) > datetime.now(timezone.utc):
                return {"week": {"error": "first week incomplete"}, "before": {}}
            return {"week": count_reviews(app, start, start + timedelta(days=7)),
                    "before": count_reviews(app, datetime(2013, 1, 1, tzinfo=timezone.utc), start)
                    if start > datetime(2013, 1, 1, tzinfo=timezone.utc) else {}}

        reviews = dict(zip(priority, pool.map(review_pair, priority)))
    snap = {"started_utc": now, "finished_utc": timestamp(), "catalog": catalog, "pages": pages, "reviews": reviews}
    tmp = SNAPSHOT.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(SNAPSHOT)


def build():
    if hashlib.sha256(INDEX_FILE.read_bytes()).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected Game Census snapshot")
    index = read_csv(INDEX_FILE)
    known = {r["app_id"]: r for r in read_csv(SOURCE / "known_games.csv")}
    if len({r["app_id"] for r in index}) != len(index):
        raise ValueError("Duplicate candidate AppID")
    return index, known


def generate(index, known):
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    observed = date.fromisoformat(snapshot["finished_utc"][:10])
    rows = []
    probes = []
    for r in index:
        app = r["app_id"]
        old = known.get(app, {})
        catalog = snapshot["catalog"][app]
        rel = catalog.get("release", {})
        page = snapshot["pages"].get(app, {})
        checks = snapshot["reviews"].get(app, {})
        launch, basis = choose_launch(catalog, page)
        day = relative_day(r["units_sold_at"], r["release_date"])
        updated_day = relative_day(r["units_sold_at"], launch)
        priority = prioritize(r)
        pre = checks.get("before", {})
        week = checks.get("week", {})
        rows.append(dict(app_id=app, name=r["name"], in_original_38=old.get("original_38","false"),
                         prior_external_case=old.get("prior_external","false"),
                         previous_window_evidence=old.get("previous_window_evidence",""),
                         indexed_release_date=r["release_date"], indexed_milestone_date=r["units_sold_at"],
                         indexed_milestone_units=r["units"], indexed_milestone_day=day,
                         indexed_pc_only=r["pc_only"], indexed_evidence_url=r["ref_url"],
                         steam_listed_release_utc=iso_utc(rel.get("steam_release_date")),
                         steam_original_release_utc=iso_utc(rel.get("original_steam_release_date")),
                         steam_early_access_exit_utc=iso_utc(rel.get("release_from_early_access_date")),
                         steam_store_lookup_status=catalog.get("status",""), steam_store_lookup_error=catalog.get("error",""),
                         checked_store_early_access_calendar=page.get("store_early_access",""),
                         screening_launch_date=launch, screening_launch_basis=basis,
                         screened_milestone_day=updated_day, full_60_days_elapsed=(date.fromisoformat(launch) + timedelta(days=59) < observed) if launch else None,
                         priority_review_probe=priority, census_window_outcome="unverified_single_milestone"))
        if priority:
            probes.append(dict(app_id=app, name=r["name"], indexed_milestone_day=day,
                               screened_milestone_day=updated_day, window_start_utc_date=launch,
                               window_end_utc_date=(date.fromisoformat(launch) + timedelta(days=6)).isoformat() if launch else "",
                               first_week_visible_purchase_reviews=week.get("indexed"), current_positive=week.get("positive"),
                               current_negative=week.get("negative"), review_lookup_error=week.get("error",""),
                               visible_purchase_reviews_before_screening_date=pre.get("indexed"), prelaunch_lookup_error=pre.get("error",""),
                               date_basis=basis, store_page_error=page.get("error",""), store_source_url=page.get("url","")))
    write_csv("candidate_registry.csv", rows)
    write_csv("priority_firstweek_review_counts.csv", probes)
    print(f"{len(rows)} distinct candidates; {len(probes)} priority probes; {sum(p['first_week_visible_purchase_reviews'] is not None for p in probes)} resolved.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="download fresh public Steam metadata and aggregate review counts")
    args = parser.parse_args()
    index, known = build()
    if args.refresh:
        refresh(index)
    generate(index, known)
