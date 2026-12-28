"""Decompose the 1C fixed-SKU change into continuing, entering and exiting positive-sale cells."""

from inputs import HERE, intervals, pd, save


def collect(p, pairs):
    rows = []
    for t, part in pairs[pairs["rank"] == 1].groupby("day"):
        z = p.iloc[p.d.searchsorted(t - 70) : p.d.searchsorted(t + 56)]
        ids = set(part.sku) | set(part.ref)
        z = z[z.item_id.isin(ids) & ~z.d.between(t - 14, t - 1)].copy()
        z["window"] = (z.d >= t).astype(int)
        g = (
            z.groupby(["item_id", "shop_id", "window"])
            .agg(q=("q", "sum"), floor=("item_price", "min"), high=("item_price", "max"))
            .unstack()
        )
        a = g.q[0].fillna(0)
        b = g.q[1].fillna(0)
        common = (a > 0) & (b > 0)
        exact = common & (g.floor.min(axis=1) > 0) & ((g.high.max(axis=1) - g.floor.min(axis=1)) < 0.005)
        stats = (
            pd.DataFrame(
                {
                    "base": a,
                    "post": b,
                    "loss": a.where(b == 0, 0),
                    "entry": b.where(a == 0, 0),
                    "common0": a.where(common, 0),
                    "common1": b.where(common, 0),
                    "exact0": a.where(exact, 0),
                    "exact1": b.where(exact, 0),
                    "both": common.astype(int),
                    "stable": exact.astype(int),
                }
            )
            .groupby("item_id")
            .sum()
        )
        for side, key in [("old", "sku"), ("reference", "ref")]:
            d = stats.loc[part[key]].reset_index(drop=True)
            d["side"] = side
            for field in ("event", "kind", "ip", "publisher"):
                d[field] = part[field].to_numpy()
            rows.append(d)
    df = pd.concat(rows).groupby(["event", "kind", "ip", "publisher", "side"], as_index=False).sum()
    save(df, "frozen/ru_store_parts.csv")


def report():
    df = pd.read_csv(HERE / "frozen/ru_store_parts.csv")
    assert (df.base == df.loss + df.common0).all() and (df.post == df.entry + df.common1).all()
    assert (df.exact0 <= df.common0).all() and (df.exact1 <= df.common1).all()
    v = pd.read_csv(HERE / "frozen/ru_pairs.csv.gz")
    v = v[v["rank"] == 1].groupby("event").sum(numeric_only=True)
    for label, s in [("old", "a"), ("reference", "b")]:
        tab = df[df.side == label].set_index("event")
        assert tab.base.equals(v[s + "_h"]) and tab.post.equals(v[s + "_q_post"])
    df["net"] = (df.post - df.base) / df.base
    df["continuing"] = (df.common1 - df.common0) / df.base
    df["coverage"] = (df.entry - df.loss) / df.base
    df["same_price"] = (df.exact1 - df.exact0) / df.base
    df["changed_price"] = df.continuing - df.same_price
    out = []
    for label, raw in [
        ("all", df),
        ("annual", df[df.kind == "A"]),
        ("main", df[df.kind == "M"]),
        ("branch", df[df.kind == "S"]),
        ("annual_ex_big", df[(df.kind == "A") & ~df.ip.isin(["fifa", "fifam", "nhl"])]),
    ]:
        cols = ["net", "continuing", "coverage", "same_price", "changed_price"]
        y = raw.set_index(["event", "publisher", "side"])[cols].unstack()
        a = y.xs("old", axis=1, level=1)
        b = y.xs("reference", axis=1, level=1)
        x = a - b
        x.insert(0, "n", 1)
        ci = intervals(x, x.index.get_level_values("publisher"))
        for term in cols:
            out.append(
                {
                    "scope": label,
                    "events": len(y),
                    "term": term,
                    "old": a[term].mean(),
                    "ref": b[term].mean(),
                    "gap": x[term].mean(),
                    "lo": ci[term][0],
                    "hi": ci[term][1],
                    "median_gap": x[term].median(),
                }
            )
    save(out, "results/store_change.csv")
    print(pd.DataFrame(out).round(3).to_string(index=False))
