"""Anonymous Amazon panel. No respondent IDs, personal fields or receipts in output."""

from inputs import file_data, intervals, np, original, pd, prior, save, source


def transactions():
    import pyarrow.parquet as pq

    c = original("us_catalog")
    z = source("us")
    file = file_data(
        z,
        "/data/raw/amazon_purchases.parquet",
        "5b7674870f14e3e9c0b230e47ab570835a8b516f20aea9b8aa3aa34a1f4711c7",
    )
    p = pq.ParquetFile(file)
    assert p.metadata.num_rows == 1850717
    rows = []
    for batch in p.iter_batches(
        columns=[
            "ASIN/ISBN (Product Code)",
            "Quantity",
            "Purchase Price Per Unit",
            "Order Date",
            "Survey ResponseID",
        ]
    ):
        t = batch.to_pandas()
        t.columns = ["sku", "units", "price", "date", "panel"]
        rows.append(t[t.sku.isin(c.sku)].copy())
    raw = pd.concat(rows, ignore_index=True)
    raw["panel"] = pd.factorize(raw.panel)[0]
    assert raw.panel.min() >= 0
    raw["wk"] = (pd.to_datetime(raw.date) - pd.Timestamp("2018-01-01")).dt.days // 7
    raw["units"] = raw.units.astype(float).astype(int)
    raw["cents"] = (raw.price.astype(float) * raw.units * 100).round().astype(int)
    # Strict cell agreement avoids guessing which account to attach on conflicting weeks.
    sums = raw.groupby(["sku", "wk"], as_index=False)[["units", "cents"]].sum()
    archived = original("us_weeks")
    ok = sums.merge(archived, validate="1:1")
    matched = raw.merge(ok[["sku", "wk"]], on=["sku", "wk"], validate="m:1").merge(c, validate="m:1")
    print(
        "Reconciled SKU weeks",
        len(ok),
        "of",
        len(archived),
        "units",
        ok.units.sum(),
        archived.units.sum(),
    )
    assert len(ok) == 5133 and len(archived) == 5139
    return matched


def connect(p, events):
    """Within-release matching on past activity. Neither future accounts nor post prices define controls."""
    from scipy.optimize import linear_sum_assignment

    match = []
    for r, b, old, nw in events:
        t = r.calendar
        records = p[(p.wk > p.w0) & (p.wk < t - 10)].sort_values(["wk", "sku"])
        if b.empty:
            continue
        tx = records.groupby("panel")
        h = tx.agg(
            first=("wk", "min"),
            last=("wk", "max"),
            n=("sku", "size"),
            titles=("work_key", "nunique"),
            gameweeks=("wk", "nunique"),
            spend=("cents", "sum"),
            platform=("platform", "last"),
        )
        h["tenure"] = t - 10 - h["first"]
        h["gap"] = t - 10 - h["last"]
        h["unit_price"] = h.spend / tx.units.sum() / 100
        h["recent"] = (
            records[records.wk >= t - 36].groupby("panel").size().reindex(h.index, fill_value=0)
        )
        h["own"] = h.index.isin(b.panel)
        h["available"] = ~h.index.isin(records[records.brand == r.ip].panel)
        h["old"] = h.index.isin(old[old.wk.between(t + 1, t + 8)].panel)
        h["new"] = h.index.isin(nw[nw.wk.between(t + 1, t + 8)].panel)
        h["new_wide"] = h.index.isin(nw[nw.wk.between(t - 8, t + 8)].panel)
        h["before"] = h.index.isin(old[old.wk.between(t - 10, t - 3)].panel)
        h["other"] = h.index.isin(
            p[(p.wk > p.w0) & (p.brand != r.ip) & p.wk.between(t + 1, t + 8)].panel
        )
        cnt = b.groupby("panel").work_key.nunique()
        feat = ["tenure", "gap", "n", "titles", "gameweeks", "recent", "unit_price"]
        for platform, sub in h.groupby("platform"):
            ia = sub.index[sub.own]
            ib = sub.index[sub.available]
            if not len(ia) or not len(ib) or platform == "?":
                continue
            z = np.log1p(sub[feat])
            cost = np.linalg.norm(
                z.loc[ia].to_numpy()[:, None, :] - z.loc[ib].to_numpy()[None, :, :], axis=2
            )
            i, j = linear_sum_assignment(cost)
            for a, c, d in zip(ia[i], ib[j], cost[i, j]):
                row = {
                    "event": r.event,
                    "ip": r.ip,
                    "kind": r.kind,
                    "calendar": t,
                    "panel": a,
                    "donor": c,
                    "dist": d,
                    "available": cnt.at[a] < b.work_key.nunique(),
                }
                for k in feat + ["old", "new", "new_wide", "before", "other"]:
                    row["a_" + k] = float(h.at[a, k])
                    row["b_" + k] = float(h.at[c, k])
                match.append(row)
    pairs = pd.DataFrame(match)
    assert (
        not pairs.duplicated(["panel", "event"]).any() and not pairs.duplicated(["donor", "event"]).any()
    )
    rows = []
    balance = []
    close = pairs[pairs.dist <= 1]
    for label, g in [
        ("unrestricted", pairs),
        ("main", close),
        ("tight", pairs[pairs.dist <= 0.5]),
        ("additional_choice", close[close.available]),
        ("except_annual", close[close.kind != "annual"]),
        ("active_26", close[(close.calendar >= 36) & (close.a_recent > 0) & (close.b_recent > 0)]),
        ("first_panel", close.sort_values(["calendar", "event"]).drop_duplicates("panel")),
    ]:
        row = {
            "scope": label,
            "n": len(g),
            "events": g.event.nunique(),
            "brands": g.ip.nunique(),
            "accounts": g.panel.nunique(),
            "controls": g.donor.nunique(),
            "median_distance": g.dist.median(),
        }
        for k in feat:
            a = g["a_" + k]
            b = g["b_" + k]
            balance.append(
                {
                    "scope": label,
                    "variable": k,
                    "series": a.mean(),
                    "reference": b.mean(),
                    "smd": (a.mean() - b.mean()) / np.sqrt((a.var() + b.var()) / 2),
                }
            )
        scores = pd.DataFrame(index=g.index)
        scores["n"] = 1
        for k in ["new", "new_wide", "old", "before", "other"]:
            a = g["a_" + k]
            b = g["b_" + k]
            row[k + "_own"] = int(a.sum())
            row[k + "_ref"] = int(b.sum())
            scores[k] = a - b
        scores["net_old"] = scores.old - scores.before
        for group in ["ip", "panel"]:
            boot = intervals(scores, g[group])
            for k in scores.columns[1:]:
                row[k + "_gap"] = scores[k].mean()
                row[k + "_" + group + "_lo"], row[k + "_" + group + "_hi"] = boot[k]
        rows.append(row)
    print(pd.DataFrame(rows).iloc[:, :20].to_string(index=False))
    save(rows, "frozen/buyer_matches.csv")
    save(balance, "frozen/buyer_balance.csv")


def panel():
    p = transactions()
    tabs = prior("多市场", "/data/sales.csv.gz")
    tabs = tabs[tabs.weeks == 8]
    assert tabs.event.nunique() == 435
    link = prior("扩样", "/inputs/us_links.csv")[["event_id", "work_key", "ip"]]
    e = tabs.drop_duplicates("event").merge(
        link, left_on=["event", "ip"], right_on=["event_id", "ip"], validate="1:1"
    )
    assert len(e) == 282
    active = {"new", "reboot", "annual", "spinoff"}
    print("Events", e.kind.value_counts().to_dict())
    group = p.groupby("brand").groups
    samples = []
    cases = []
    linked = []
    for r in e.itertuples():
        t = r.calendar
        assert r.work_key not in set(tabs.work[tabs.event == r.event])
        s = p.loc[group[r.ip]]
        old = s[s.work_key.isin(tabs.work[tabs.event == r.event]) & (s.w0 < t - 2) & (s.wk > s.w0)]
        # Select panel history ahead of the baseline. The same works must have appeared in the panel by then.
        b = old[old.wk < t - 10]
        priorbuyers = set(b.panel)
        nw = s[(s.work_key == r.work_key) & (s.w0 == t)]
        if not ((s.work_key == r.work_key) & (s.w0 == t)).any():
            continue
        counts = b.groupby("panel").work_key.nunique()
        other = set(counts.index[counts < b.work_key.nunique()])
        # Only earlier observed titles, including distinct SKUs of these titles available at baseline.
        old = old[(old.work_key.isin(b.work_key)) & (old.w0 < t - 10)]
        held = set(zip(b.panel, b.work_key))
        old = old.assign(repeat=[(i, k) in held for i, k in zip(old.panel, old.work_key)])
        if r.kind in active:
            linked.append((r, b, old, nw))
        # New release purchasers counted separately even if there are no documented prior buyers.
        for scope, begin, end in [("after", t + 1, t + 8), ("incl_launch", t - 8, t + 8)]:
            post = nw[nw.wk.between(begin, end)]
            purchasers = set(post.panel)
            current = old[old.wk.between(begin, end)]
            cases.append(
                {
                    "event": r.event,
                    "ip": r.ip,
                    "kind": r.kind,
                    "scope": scope,
                    "buyers": len(purchasers),
                    "items": post.units.sum(),
                    "cents": post.cents.sum(),
                    "prior": len(priorbuyers & purchasers),
                    "joint": len(set(current.panel) & purchasers),
                }
            )
        for name, persons in [
            ("since2018", priorbuyers),
            ("lookback26", set(b[b.wk >= t - 36].panel) if t >= 36 else set()),
        ]:
            if not persons:
                continue
            a = old[old.wk.between(t - 10, t - 3)]
            y = old[old.wk.between(t + 1, t + 8)]
            peer = p[(p.brand != r.ip) & (p.wk > p.w0)]
            new = set(nw[nw.wk.between(t + 1, t + 8)].panel)
            inclusive = set(nw[nw.wk.between(t - 8, t + 8)].panel)
            before = set(a[~a["repeat"]].panel)
            after = set(y[~y["repeat"]].panel)
            repeat = set(y[y["repeat"]].panel)
            other_b = set(peer[peer.wk.between(t - 10, t - 3)].panel)
            other_y = set(peer[peer.wk.between(t + 1, t + 8)].panel)
            for person in sorted(persons):
                samples.append(
                    {
                        "event": r.event,
                        "ip": r.ip,
                        "kind": r.kind,
                        "scope": name,
                        "panel": person,
                        "publisher": r.publisher,
                        "date": r.date_ok,
                        "opportunity": person in other,
                        "n": 1,
                        "old_before": int(person in before),
                        "old_after": int(person in after),
                        "old_repeat": int(person in repeat),
                        "new": int(person in new),
                        "new_wide": int(person in inclusive),
                        "other_before": int(person in other_b),
                        "other_after": int(person in other_y),
                        "diff_old": int(person in after) - int(person in before),
                        "diff_new": int(person in new) - int(person in after),
                        "both": int(person in new and person in after),
                    }
                )
    connect(p, linked)
    from consumer_prediction import experiment

    experiment(p, linked)
    q = pd.DataFrame(samples)
    rows = []
    for name, v in q.groupby("scope"):
        v = v[v.kind.isin(active)]
        for what, g in [
            ("all", v),
            ("additional_choice", v[v.opportunity]),
            ("annual", v[v.kind == "annual"]),
            ("except_annual", v[v.kind != "annual"]),
            ("date_checked", v[v.date == 1]),
            ("non_nintendo", v[v.publisher != "nintendo"]),
            (
                "first_per_panel",
                v.assign(t=v.event.map(e.set_index("event").calendar))
                .sort_values(["t", "event"])
                .drop_duplicates("panel"),
            ),
        ]:
            row = {
                "history": name,
                "scope": what,
                "events": g.event.nunique(),
                "brands": g.ip.nunique(),
                "publishers": g.publisher[~g.publisher.isin(["unknown", "unmapped"])].nunique(),
                "accounts": g.panel.nunique(),
            }
            x = g.loc[:, "n":"both"]
            row.update(x.sum().to_dict())
            for group in ["panel", "ip"]:
                iv = intervals(x, g[group])
                for metric in ["diff_old", "diff_new", "new", "old_after"]:
                    row[metric + "_" + group + "_lo"], row[metric + "_" + group + "_hi"] = iv[metric]
            rows.append(row)
    print(pd.DataFrame(rows).iloc[:, :19].to_string(index=False))
    save(rows, "frozen/buyer_cohorts.csv")
    results = []
    for scope, g in pd.DataFrame(cases).groupby("scope"):
        for name, m in [
            ("all_dated", g),
            ("fresh", g[g.kind.isin(active)]),
            ("new_only", g[g.kind == "new"]),
            ("reissue", g[~g.kind.isin(active)]),
        ]:
            results.append(
                dict(
                    window=scope,
                    sample=name,
                    events=len(m),
                    observed=(m.buyers > 0).sum(),
                    brands=m.ip.nunique(),
                    **m[["buyers", "items", "cents", "prior", "joint"]].sum().to_dict(),
                )
            )
    save(results, "frozen/new_purchases.csv")
    print(pd.DataFrame(results).to_string(index=False))


if __name__ == "__main__":
    panel()
