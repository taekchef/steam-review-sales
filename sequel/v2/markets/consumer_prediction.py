"""Buyer ranking. Never persists accounts, model parameters, receipts or individual scores."""

import hashlib

from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from inputs import intervals, np, original, pd, save


def bucket(value):
    return int(hashlib.sha256(str(value).encode()).hexdigest()[:10], 16) % 3


BASE = [
    "age",
    "gap",
    "orders",
    "titles",
    "active_weeks",
    "recent",
    "unit_price",
    "has_platform",
    "last_platform",
    "annual",
    "spinoff",
    "sin",
    "cos",
]
MODELS = ["random", "history_rule", "activity", "series"]


def construct(p, linked):
    parts = []
    calendar = original("us_dates").set_index("event_id").platform
    for r, b, old, nw in linked:
        t = r.calendar
        records = p[(p.wk > p.w0) & (p.wk < t - 10)].sort_values(["wk", "sku"])
        if records.empty:
            continue
        held = records.groupby("panel")
        h = held.agg(
            first=("wk", "min"),
            last=("wk", "max"),
            orders=("sku", "size"),
            titles=("work_key", "nunique"),
            active_weeks=("wk", "nunique"),
            money=("cents", "sum"),
            platform=("platform", "last"),
        )
        h["age"] = t - 10 - h["first"]
        h["gap"] = t - 10 - h["last"]
        h["recent"] = (
            records[records.wk >= t - 36].groupby("panel").size().reindex(h.index, fill_value=0)
        )
        h["unit_price"] = h.money / held.units.sum() / 100
        h[BASE[:7]] = np.log1p(h[BASE[:7]])
        devices = set(calendar.at[r.event].split("|"))
        devices = {d for d in records.platform.unique() if set(d.split("+")) & devices}
        h["has_platform"] = h.index.isin(records[records.platform.isin(devices)].panel)
        h["last_platform"] = h.platform.isin(devices)
        h["annual"] = r.kind == "annual"
        h["spinoff"] = r.kind == "spinoff"
        h["sin"] = np.sin(2 * np.pi * pd.Timestamp(r.release).month / 12)
        h["cos"] = np.cos(2 * np.pi * pd.Timestamp(r.release).month / 12)
        h["history"] = h.index.isin(b.panel)
        h["new"] = h.index.isin(nw[nw.wk.between(t + 1, t + 8)].panel)
        h["catalog"] = h.index.isin(old[old.wk.between(t + 1, t + 8)].panel)
        h["panel_fold"] = h.index.map(bucket)
        h["publisher"] = r.publisher
        h["pub_fold"] = bucket(r.publisher)
        h["ip"] = r.ip
        h["event"] = r.event
        h["year"] = pd.Timestamp(r.release).year
        h["end"] = pd.Timestamp("2018-01-01") + pd.Timedelta(days=(t + 9) * 7 - 1)
        parts.append(h.reset_index())
    return pd.concat(parts, ignore_index=True)


def experiment(p, linked):
    a = construct(p, linked)
    print(
        "User opportunities",
        a.groupby("year").agg(
            n=("panel", "size"),
            titles=("event", "nunique"),
            new=("new", "sum"),
            catalog=("catalog", "sum"),
        ),
    )
    audits = []
    results = []
    complete = []
    for (year, pubfold, fold), test in a[a.year >= 2020].groupby(["year", "pub_fold", "panel_fold"]):
        limit = pd.Timestamp(year=year, month=1, day=1) - pd.Timedelta(weeks=10)
        tr = a[(a.end < limit) & (a.pub_fold != pubfold) & (a.panel_fold != fold) & ~a.ip.isin(test.ip)]
        assert not (
            set(tr.panel) & set(test.panel)
            or set(tr.ip) & set(test.ip)
            or set(tr.publisher) & set(test.publisher)
        )
        for target in ["new", "catalog"]:
            audits.append(
                {
                    "year": year,
                    "release_fold": pubfold,
                    "buyer_fold": fold,
                    "target": target,
                    "train_events": tr.event.nunique(),
                    "training": len(tr),
                    "training_y": tr[target].sum(),
                    "latest": tr.end.max(),
                    "earliest_cut": limit,
                    "testing": len(test),
                    "test_events": test.event.nunique(),
                    "testing_y": test[target].sum(),
                    "panel_overlap": 0,
                    "brand_overlap": 0,
                    "publisher_overlap": 0,
                }
            )
            assert tr[target].nunique() == 2
            scores = test[["event", "publisher", "ip", "year", target, "history"]].copy()
            scores["random"] = 0.0
            scores["history_rule"] = scores.history.astype(float)
            for name, cols in [("activity", BASE), ("series", BASE + ["history"])]:
                scaler = StandardScaler()
                x = scaler.fit_transform(tr[cols])
                clf = LogisticRegression(C=0.1, max_iter=500, tol=1e-8).fit(x, tr[target])
                scores[name] = clf.predict_proba(scaler.transform(test[cols]))[:, 1]
            for (event, ip, pub), s in scores.groupby(["event", "ip", "publisher"]):
                n = len(s)
                k = int(np.ceil(0.1 * n))
                record = {
                    "year": year,
                    "event": event,
                    "brand": ip,
                    "publisher": pub,
                    "target": target,
                    "n": n,
                    "y": s[target].sum(),
                    "selected": k,
                }
                for model in MODELS:
                    vals = s[model].round(12)
                    t = vals.nlargest(k).iloc[-1]
                    mask = (vals > t).astype(float) + (vals == t).astype(float) * (
                        k - (vals > t).sum()
                    ) / (vals == t).sum()
                    assert np.isclose(mask.sum(), k)
                    record[model] = (mask * s[target]).sum()
                    if model in ["activity", "series"]:
                        record[model + "_sse"] = ((s[target] - s[model]) ** 2).sum()
                complete.append(record)
                if tr[target].sum() >= 10:
                    results.append(record)
    save(audits, "frozen/ranking_audit.csv")
    summarize(results, "frozen/ranking.csv")
    summarize(complete, "frozen/ranking_all_folds.csv")


def summarize(results, path):
    grouped = (
        pd.DataFrame(results)
        .groupby(["target", "year", "event", "brand", "publisher"], as_index=False)
        .sum()
    )
    # Suppress event-level data; use all predictions only in the grouped metrics.
    rows = []
    for target, x in grouped.groupby("target"):
        for label, sub in [
            ("all", x),
            ("2020", x[x.year == 2020]),
            ("2021+", x[x.year >= 2021]),
            ("known", x[~x.publisher.isin(["unknown", "unmapped"])]),
        ]:
            if sub.empty:
                continue
            res = {
                "target": target,
                "scope": label,
                "events": len(sub),
                "brands": sub.brand.nunique(),
                "publishers": sub.publisher[~sub.publisher.isin(["unknown", "unmapped"])].nunique(),
                "opportunities": sub.n.sum(),
                "selected": sub.selected.sum(),
                "positive": sub.y.sum(),
            }
            for m in MODELS:
                res[m] = sub[m].sum()
            for m in ("activity", "series"):
                res[m + "_brier"] = sub[m + "_sse"].sum() / sub.n.sum()
            z = pd.DataFrame(
                {
                    "n": sub.selected,
                    "gain": sub.series - sub.activity,
                    "delta_brier": sub.series_sse - sub.activity_sse,
                }
            )
            res["gain"] = z.gain.sum() / z.n.sum()
            res["gain_low"], res["gain_high"] = intervals(z, sub.brand)["gain"]
            z["n"] = sub.n
            res["brier_low"], res["brier_high"] = intervals(z, sub.brand)["delta_brier"]
            rows.append(res)
    save(rows, path)
    print(pd.DataFrame(rows).round(5).to_string(index=False))
