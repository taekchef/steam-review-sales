"""Download all public purchase-tagged first-week negative reviews in the three study languages."""

import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time as daytime, timedelta, timezone

import pandas as pd
import requests

from sample import DATA


API = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
LANGUAGES = ["english", "schinese", "tchinese"]
CACHE = DATA / "source" / "reviews"


def query(session, args):
    for attempt in range(5):
        try:
            response = session.get(API, params={"input_json": json.dumps(args)}, timeout=(12, 35))
            if response.status_code == 429:
                time.sleep(max(5, int(response.headers.get("Retry-After", 10))))
            response.raise_for_status()
            result = response.json()["response"]
            if "query_summary" not in result:
                raise ValueError(f"Missing Steam review response: {args['appid']}")
            return result
        except requests.RequestException as exc:
            if exc.response is not None and 400 <= exc.response.status_code < 500 and exc.response.status_code != 429:
                raise
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def fetch_interval(session, appid, start, end, *, review_type=2, languages=LANGUAGES):
    args = dict(appid=appid, filter=1, review_type=review_type, purchase_type=0, languages=languages,
                date_range_start=start, date_range_end=end, num_per_page=100)
    records = {}
    cursors = set()
    reported = None
    while True:
        result = query(session, args)
        page = result.get("reviews", [])
        if reported is None:
            reported = result.get("total_matching")
        for item in page:
            created = item["timestamp_created"]
            review_id = item["recommendationid"]
            records[review_id] = dict(id=review_id, created=created, updated=item.get("timestamp_updated"),
                                      steam_purchase=item.get("steam_purchase"), voted_up=item.get("voted_up"),
                                      language=item["language"], minutes=item["author"].get("playtime_at_review"),
                                      text=item.get("review", ""))
        cursor = result.get("cursor")
        if not cursor or cursor in cursors or (reported is not None and len(records) == reported):
            break
        cursors.add(cursor)
        args["cursor"] = cursor

    if reported is None:
        # Steam can omit a zero-valued total in its protobuf JSON.
        if records:
            raise ValueError(f"Missing nonzero index total for {appid}")
        reported = 0
    return records, reported


def fetch_game(appid, release):
    path = CACHE / f"{appid}_{release}.json.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as cached:
            if json.load(cached).get("schema") == 2:
                return
    first = datetime.combine(date.fromisoformat(release), daytime.min, tzinfo=timezone.utc)
    start = int(first.timestamp())
    end = int((first + timedelta(days=7)).timestamp()) - 1
    with requests.Session() as session:
        records, reported = fetch_interval(session, appid, start, end)
        daily_counts = []
        if len(records) != reported:
            for offset in range(7):
                day_start = start + offset * 86400
                daily, count = fetch_interval(session, appid, day_start, day_start + 86400 - 1)
                daily_counts.append(count)
                records.update(daily)
    rejected = []
    valid = []
    for row in records.values():
        reasons = []
        if row["voted_up"] is not False:
            reasons.append("not_negative")
        if row["steam_purchase"] is not True:
            reasons.append("not_steam_purchase")
        if row["language"] not in LANGUAGES or not start <= row["created"] <= end:
            reasons.append("outside_language_or_dates")
        if reasons:
            rejected.append(dict(id=row["id"], reasons=reasons, updated=row["updated"]))
        else:
            valid.append(row)
    payload = dict(schema=2, app_id=appid, release_day=release, start_utc=start, end_utc=end,
                   fetched_utc=datetime.now(timezone.utc).isoformat(), languages=LANGUAGES,
                   api_total=reported, daily_recheck_totals=daily_counts, returned_unique=len(records),
                   rejected=rejected, reviews=sorted(valid, key=lambda x: (x["created"], x["id"])))
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as output:
        json.dump(payload, output, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(path)
    print(f"{appid}: {reported} indexed, {len(records)} returned, {len(valid)} eligible before edit check", flush=True)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    games = pd.read_csv(DATA / "games.csv").query('status == "eligible"').sort_values("archive_reviews_d7", ascending=False)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {pool.submit(fetch_game, row.app_id, row.release_day): row.app_id for row in games.itertuples()}
        errors = []
        for job in as_completed(jobs):
            try:
                job.result()
            except Exception as exc:
                errors.append(f"{jobs[job]}: {exc}")
    if errors:
        raise RuntimeError("Incomplete games; completed snapshots are reusable. " + " | ".join(errors))
