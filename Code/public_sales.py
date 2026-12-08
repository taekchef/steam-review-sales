"""Reproduce the developer's daily net sales chart and match public launch-week reviews."""

import argparse
import hashlib
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import requests
from PIL import Image

from analyze import CONTENT, TECHNICAL
from reviews import LANGUAGES, fetch_interval
from sample import DATA, SOURCE


MERCHANT = 3829280
LAUNCH = {MERCHANT: date(2026, 8, 12), 1299430: date(2020, 10, 30)}
CHART_URL = "https://i.redd.it/vps68g96l54i1.png"
CHART_SHA256 = "83295c0d03019ef497923e52b6885df05f15f80aa361eabca21ce24472eba2db"
CHART = SOURCE / "merchant-eden-daily.png"
WEEK1 = DATA / "public_sales_week1_reviews.csv"


def read_chart():
    if hashlib.sha256(CHART.read_bytes()).hexdigest() != CHART_SHA256:
        raise ValueError("Image differs from the developer's original 1760 x 1100 PNG")
    with Image.open(CHART) as image:
        bars = (np.asarray(image.convert("RGB")) == [231, 102, 36]).all(axis=2)
    # September 1 and October 1 lie at x=446 and x=882. The zero and 50
    # grid lines are 116 pixels apart. Each integer therefore has a distinct height.
    dates = pd.date_range(LAUNCH[MERCHANT], date(2026, 11, 26)).date
    records = []
    for day_number, day in enumerate(dates, start=1):
        x = round(446 + (day - date(2026, 9, 1)).days * (882 - 446) / 30)
        slab = bars[176:1022, x - 6:x + 7]
        # A grey annotation crosses one bar. Read its full width and require
        # the outermost colored row to agree with the majority-width reading.
        occupied = np.flatnonzero(slab.any(axis=1)) + 176
        majority = np.flatnonzero(slab.sum(axis=1) > slab.shape[1] // 2) + 176
        if not np.array_equal(occupied, majority):
            raise ValueError(f"Ambiguous bar on {day}")
        height = 0
        if occupied.size:
            if occupied[-1] == 1010:
                height = 1011 - int(occupied[0])
            elif occupied[0] == 1011:
                height = 1010 - int(occupied[-1])
            else:
                raise ValueError(f"Bar detached from zero on {day}")
        units = round(height * 50 / 116)
        if abs(height - units * 116 / 50) > 1:
            raise ValueError(f"Bar height inconsistent with integer units on {day}")
        records.append((MERCHANT, day, day_number, units))
    return pd.DataFrame(records, columns=["app_id", "source_date", "release_day_number", "net_steam_units_from_chart"])


def fetch_reviews():
    rows = []
    with requests.Session() as session:
        for app_id, release in LAUNCH.items():
            first = datetime.combine(release, datetime.min.time(), tzinfo=timezone.utc)
            start, end = int(first.timestamp()), int((first + timedelta(days=7)).timestamp()) - 1
            reviews, reported = fetch_interval(session, app_id, start, end, review_type=0, languages=["all"])
            if len(reviews) != reported:
                raise ValueError(f"Incomplete review index for {app_id}")
            fetched = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for r in sorted(reviews.values(), key=lambda row: (row["created"], row["id"])):
                if not start <= r["created"] <= end or r["steam_purchase"] is not True or not isinstance(r["voted_up"], bool):
                    raise ValueError(f"Unexpected purchase, vote or review date for {app_id}")
                in_week = r["updated"] is not None and r["created"] <= r["updated"] <= end
                text = r["text"].strip()
                code_text = in_week and not r["voted_up"] and r["language"] in LANGUAGES and bool(text)
                rows.append(dict(app_id=app_id, created_unix_utc=r["created"], updated_unix_utc=r["updated"],
                                 language=r["language"], recommended=r["voted_up"], minutes_at_review=r["minutes"],
                                 last_edit_in_week=in_week, technical_mention=bool(TECHNICAL.search(text)) if code_text else None,
                                 content_mention=bool(CONTENT.search(text)) if code_text else None, fetched_utc=fetched))
    snapshot = WEEK1.with_suffix(".tmp")
    pd.DataFrame(rows).to_csv(snapshot, index=False)
    snapshot.replace(WEEK1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="retrieve the public chart if missing and refresh reviews")
    args = parser.parse_args()
    if args.fetch and not CHART.exists():
        response = requests.get(CHART_URL, timeout=45)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != CHART_SHA256:
            raise ValueError("Downloaded image differs from source")
        SOURCE.mkdir(parents=True, exist_ok=True)
        CHART.write_bytes(response.content)
    sales = read_chart()
    if args.fetch:
        fetch_reviews()
    sales.to_csv(DATA / "merchant_eden_daily_sales.csv", index=False)
    units = sales.net_steam_units_from_chart
    print(f"Days 1–7: {units.iloc[:7].sum()}, 8–60: {units.iloc[7:60].sum()}, 1–60: {units.iloc[:60].sum()}, all: {units.sum()}")
