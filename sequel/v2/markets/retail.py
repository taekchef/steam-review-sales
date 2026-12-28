"""New same-channel controls. Only store the selected SKU-window aggregates."""

from inputs import HERE, file_data, intervals, np, original, pd, save, source


def read_raw():
    z = source("ru")
    i = pd.read_csv(
        file_data(
            z, "/data/items.csv", "4e606be321bd5f0e0d6dc35fe4c3eb15ded96eef6305cc6d7aa3187ee3b6a85d"
        )
    )
    p = pd.read_csv(
        file_data(
            z,
            "/data/sales_train.csv",
            "aa23f232a697beffc7764e06a3ede7007eba8c222ad7babbf61bd98841a65972",
        )
    )
    assert len(p) == 2935849
    i = i.set_index("item_id").sort_index()
    cat = i.item_category_id
    # Focus on PC standard editions and console game classes, no add-on or digital category.
    i = i[cat.isin([18, 19, 20, 21, 22, 23, 24, 30])].copy()
    i["first"] = i.item_name.str.casefold().str.extract(r"([a-zа-я0-9]+)", expand=False).fillna("")
    i["valid"] = ~i.item_name.str.contains(
        r"предзаказ|предварительн|дополнени|абонемент|dlc|season pass|код на|подписк|предоплат",
        case=False,
        na=False,
    )
    reg = original("ru_registry")
    p = p[p.item_id.isin(set(i.index) | set(reg.item_id)) & (p.item_cnt_day > 0)].copy()
    p["d"] = (pd.to_datetime(p.date, format="%d.%m.%Y") - pd.Timestamp("2013-01-01")).dt.days
    p["q"] = p.item_cnt_day.astype(int)
    assert (p.q == p.item_cnt_day).all()
    p["rub"] = p.item_price.clip(lower=0) * p.q
    p["priced"] = p.q * (p.item_price > 0)
    check = (
        p[p.item_id.isin(reg.item_id)]
        .groupby(["item_id", "d"], as_index=False)[["q", "priced", "rub"]]
        .sum()
    )
    old = original("ru_sales")
    check = check.merge(old, on=["item_id", "d"], validate="1:1", suffixes=("", "_legacy"))
    assert len(check) == len(old) == 188557
    for c in ["q", "priced", "rub"]:
        assert np.allclose(check[c], check[c + "_legacy"], rtol=0, atol=0.01)
    i["work"] = i.index.map(reg.set_index("item_id").wid)
    i["brand"] = i.index.map(reg.set_index("item_id").ip)
    # Include any focal registry item regardless of the title rule.
    i = i[i.valid | i.work.notna()]
    p = p[p.item_id.isin(i.index)].sort_values("d", kind="stable")
    assert p.d.min() == 0 and p.d.max() == 1033
    return i, p


def collect():
    i, p = read_raw()
    ev = original("cohort_RU")
    first = p.groupby("item_id").d.min()
    index = i.index
    ix = index.get_indexer(p.item_id)

    def mat(col):
        a = np.zeros((len(i), 1035))
        np.add.at(a, (ix, p.d.to_numpy() + 1), p[col].to_numpy())
        return a.cumsum(axis=1)

    Q = mat("q")
    M = mat("rub")
    P = mat("priced")

    def agg(a, b):
        if b > 1034:
            return np.full((len(i), 3), np.nan)
        return np.column_stack([A[:, b] - A[:, a] for A in (Q, M, P)])

    timeline = original("ru_events")
    timeline["day"] = (pd.to_datetime(timeline.anchor) - pd.Timestamp("2013-01-01")).dt.days
    rows = []
    coverage = []
    for t, launches in ev.groupby("calendar"):
        cut = t - 14
        w = p.iloc[p.d.searchsorted(t - 70) : p.d.searchsorted(cut)]
        base = agg(t - 70, cut)
        f = pd.DataFrame(index=index)
        f["h"] = base[:, 0]
        f["p0"] = base[:, 1] / np.where(base[:, 2] > 0, base[:, 2], np.nan)
        f["shops"] = w.groupby("item_id").shop_id.nunique()
        f["age"] = cut - first.reindex(index)
        a = agg(t - 70, t - 42)[:, 0]
        f["trend"] = np.log1p(f.h - a) - np.log1p(a)
        b = f[(f.h > 0) & (f.p0 > 0) & (base[:, 0] == base[:, 2])].copy()
        periods = {
            "pre": (t - 14, t),
            "open": (t, t + 28),
            "late": (t + 28, t + 56),
            "post": (t, t + 56),
            "six": (t, t + 168),
        }
        for name, (lo, hi) in periods.items():
            q, r, c = agg(lo, hi)[index.get_indexer(b.index)].T
            b["q_" + name] = q
            b["r_" + name] = r
            b["p_" + name] = r / np.where((c > 0) & (c == q), c, np.nan)
        b["r0"] = b.h * b.p0
        # Baseline features only. The class is matched exactly.
        z = np.log1p(b[["h", "p0", "shops", "age"]]) * [1, 1, 0.6, 0.4]
        z["trend"] = 0.5 * b.trend
        active = set(timeline.ip[timeline.day.between(t - 70, t + 55)])
        pool = i.loc[b.index]
        pool = pool[~pool.brand.isin(active) & pool.valid]
        for key, obs in launches.groupby("event"):
            row = obs.iloc[0]
            focal = i.loc[b.index]
            focal = focal[focal.work.isin(obs.work)]
            donor = pool[~pool["first"].isin(focal["first"])]
            eligible = set()
            for sku, g in focal.iterrows():
                targets = donor.index[donor.item_category_id == g.item_category_id]
                if len(targets) < 3:
                    continue
                eligible.update(targets)
                sims = np.linalg.norm(z.loc[targets].to_numpy() - z.loc[sku].to_numpy(), axis=1)
                top = np.argsort(sims, kind="stable")[:3]
                for rank, j in enumerate(top, 1):
                    ref = targets[j]
                    rows.append(
                        dict(
                            event=key,
                            ip=row.ip,
                            genre=row.genre,
                            kind=row.kind,
                            publisher=row.publisher,
                            day=t,
                            sku=sku,
                            ref=ref,
                            category=g.item_category_id,
                            work=int(g.work),
                            external=int(pd.isna(i.at[ref, "work"])),
                            rank=rank,
                            dist=sims[j],
                            **{"a_" + v: x for v, x in b.loc[sku].items()},
                            **{"b_" + v: x for v, x in b.loc[ref].items()},
                        )
                    )
            coverage.append(
                {
                    "event": key,
                    "publisher": row.publisher,
                    "genre": row.genre,
                    "kind": row.kind,
                    "all_baseline": obs.h.sum(),
                    "class_baseline": b.loc[focal.index, "h"].sum(),
                    "eligible_references": len(eligible),
                    "external_references": i.loc[sorted(eligible), "work"].isna().sum(),
                }
            )
    v = pd.DataFrame(rows)
    # Quantity and money of distinct SKU-day observations rather than adding overlapping event totals.
    horizon = np.zeros((len(index), 1034), dtype=bool)
    scope = []
    for label, reg in [
        ("old", v[["sku", "day"]]),
        ("peers", v[["ref", "day"]]),
        ("outside", v[v.external == 1][["ref", "day"]]),
    ]:
        horizon[:] = False
        for sku, t in reg.drop_duplicates().itertuples(index=False, name=None):
            horizon[index.get_loc(sku), t - 70 : t + 56] = True
        obs = p[horizon[ix, p.d.to_numpy()]]
        scope.append(
            {
                "group": label,
                "sku": obs.item_id.nunique(),
                "days": obs.d.nunique(),
                "stores": obs.shop_id.nunique(),
                "receipts_rows": len(obs),
                "sku_days": obs[["item_id", "d"]].drop_duplicates().shape[0],
                "units": obs.q.sum(),
                "priced": obs.priced.sum(),
                "revenue": obs.rub.sum(),
            }
        )
    print(pd.DataFrame(scope))
    save(v, "frozen/ru_pairs.csv.gz")
    save(coverage, "frozen/ru_coverage.csv")
    save(scope, "frozen/ru_exposure.csv")
    import stores

    stores.collect(p, v)


def report():
    v = pd.read_csv(HERE / "frozen/ru_pairs.csv.gz")
    assert (v.groupby(["event", "sku"]).size() == 3).all()
    assert not (v.sku == v.ref).any()
    print(
        "1C rows", len(v), "events", v.event.nunique(), "old", v.sku.nunique(), "donors", v.ref.nunique()
    )

    def metrics(b, domain, term):
        step = {"pre": 0.25, "open": 0.50, "late": 0.50, "post": 1, "six": 3}[term]
        x = b[b.a_q_six.notna()].copy() if term == "six" else b.copy()
        if x.empty:
            return
        for side in "ab":
            qty = x[side + "_q_" + term]
            rev = x[side + "_r_" + term]
            factor = x[side + "_p_" + term] / x[side + "_p0"]
            x[side + "_grow"] = (qty > x[side + "_h"] * step).astype(float)
            x[side + "_take"] = (rev > x[side + "_r0"] * step).astype(float)
            x[side + "_lost"] = (qty == 0).astype(float)
            x[side + "_discount"] = factor.le(0.9).astype(float).where(factor.notna())
            x[side + "_log"] = np.log1p(qty) - np.log1p(x[side + "_h"] * step)
        for var in ["grow", "take", "lost", "log"]:
            x[var] = x["a_" + var] - x["b_" + var]
        cols = ["grow", "take", "lost", "log"]
        tab = x.groupby(["publisher", "event"]).mean(numeric_only=True)
        y = tab[cols].copy()
        y.insert(0, "n", 1)
        ci = (
            intervals(y, tab.index.get_level_values(0))
            if tab.index.get_level_values(0).nunique() >= 2
            else None
        )
        record = {
            "sample": domain,
            "term": term,
            "pairs": len(x),
            "old_sku_event": x[["event", "sku"]].drop_duplicates().shape[0],
            "events": x.event.nunique(),
            "publishers": x.publisher.nunique(),
            "genres": x.genre.nunique(),
            "brands": x.ip.nunique(),
            "price_both": (x.a_discount.notna() & x.b_discount.notna()).sum(),
        }
        for k in cols:
            record.update(
                {
                    k + "_a": tab["a_" + k].mean(),
                    k + "_b": tab["b_" + k].mean(),
                    k + "_delta": tab[k].mean(),
                }
            )
            if ci:
                record[k + "_lo"], record[k + "_hi"] = ci[k]
        results.append(record)

    results = []
    m = v[v["rank"] == 1]
    timeline = original("ru_events")
    timeline["day"] = (pd.to_datetime(timeline.anchor) - pd.Timestamp("2013-01-01")).dt.days
    reference = m.ref.map(original("ru_registry").set_index("item_id").ip)
    quiet = np.array(
        [
            not (
                timeline.ip.isin([x, y]) & (timeline.event != e) & timeline.day.between(t - 70, t + 167)
            ).any()
            for e, x, y, t in zip(m.event, m.ip, reference, m.day)
        ]
    )
    priced = m[m.a_p_post.notna() & m.b_p_post.notna()].copy()
    for col in "ab":
        priced[col + "_ratio"] = priced[col + "_p_post"] / priced[col + "_p0"]
    for sample, b in [
        ("nearest", m),
        ("all3", v),
        ("outside", m[m.external == 1]),
        ("tight", m[m.dist <= 0.5]),
        ("main", m[m.kind == "M"]),
        ("annual", m[m.kind == "A"]),
        ("annual_ex_big", m[(m.kind == "A") & ~m.ip.isin(["fifa", "nhl", "fifam"])]),
        ("annual_three", v[v.kind == "A"]),
        ("main_three", v[v.kind == "M"]),
        ("annual_tight", m[(m.kind == "A") & (m.dist <= 0.5)]),
        ("main_tight", m[(m.kind == "M") & (m.dist <= 0.5)]),
        ("annual_quiet", m[(m.kind == "A") & quiet]),
        ("main_quiet", m[(m.kind == "M") & quiet]),
        ("branch", m[m.kind == "S"]),
        ("price_observed", priced),
        ("stable", priced[priced.a_ratio.between(0.9, 1.1) & priced.b_ratio.between(0.9, 1.1)]),
        ("cut_only_old", priced[(priced.a_ratio < 0.9) & (priced.b_ratio >= 0.9)]),
        ("cut_only_ref", priced[(priced.b_ratio < 0.9) & (priced.a_ratio >= 0.9)]),
        ("cut_both", priced[(priced.b_ratio < 0.9) & (priced.a_ratio < 0.9)]),
    ]:
        for term in (
            ["pre", "open", "late", "post", "six"]
            if b is not priced and sample not in ["stable", "cut_only_old", "cut_only_ref", "cut_both"]
            else ["post"]
        ):
            metrics(b, sample, term)
    for name in sorted(m.publisher[m.kind == "A"].unique()):
        metrics(m[(m.kind == "A") & (m.publisher != name)], "annual_drop_" + name, "six")
    out = pd.DataFrame(results)
    print(out[out.term == "post"].iloc[:, :18].round(3).to_string(index=False))
    save(out, "results/retail_summary.csv")
    balance = []
    for name, b in [("nearest", m), ("tight", m[m.dist <= 0.5])]:
        for term in ["h", "p0", "shops", "age", "trend"]:
            a = b["a_" + term]
            c = b["b_" + term]
            balance.append(
                {
                    "sample": name,
                    "term": term,
                    "own": a.mean(),
                    "ref": c.mean(),
                    "smd": (a.mean() - c.mean()) / np.sqrt((a.var() + c.var()) / 2),
                }
            )
    save(balance, "results/retail_balance.csv")


if __name__ == "__main__":
    collect()
    report()
