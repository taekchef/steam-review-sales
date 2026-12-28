"""Reproduce the Russian non-action evidence offline. Python 3.11+."""

import os

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

import hashlib
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "frozen"
OUT = ROOT / "results"
START = pd.Timestamp("2013-01-01")
N_WEEKS = 147  # Last five days enter coverage only.
SEED = 27311


def save(df, name):
    target = OUT / name
    pd.DataFrame(df).to_csv(
        target,
        index=False,
        encoding="utf-8-sig",
        lineterminator="\n",
        float_format="%.12g",
        compression={"method": "gzip", "mtime": 0} if name.endswith(".gz") else None,
    )


def read():
    for line in (DATA / "SHA256SUMS").read_text().splitlines():
        digest, file = line.split()
        assert hashlib.sha256((DATA / file).read_bytes()).hexdigest() == digest, file
    x = pd.read_csv(DATA / "catalog.csv.gz").set_index("sku")
    p = pd.read_csv(DATA / "weekly.csv.gz")
    e = pd.read_csv(DATA / "dated.csv")
    assert len(x) == 3815 and x.index.is_unique and not p.duplicated(["sku", "week"]).any()
    assert p.week.max() == 147 and p.week.min() == 0
    s = x[x.scope != "outside"]
    assert (p.priced == p.q).all() and (p.net_priced == p.net_q).all()
    assert (p.net_q <= p.q).all() and (p.net_days <= p.sales_days).all()
    assert p[p.sku.isin(s[s.prior.eq(1)].index)].net_q.sum() == 0
    for key in ("q", "returns", "sales_days", "rub"):
        check = p.groupby("sku")[key].sum().reindex(s.index, fill_value=0)
        assert np.allclose(check, s["units" if key == "q" else key], atol=0.01, rtol=0)
    return x, p, e


def coverage(x, p):
    out = []

    def subset(name, items):
        a = p[p.sku.isin(items.index)]
        paid = items[items.units > 0]
        out.append(
            dict(
                group=name,
                skus=len(items),
                sold_skus=len(paid),
                named_series_or_singles=paid.ip.nunique(),
                series_2plus=int((paid.groupby("ip").work.nunique() > 1).sum()),
                publisher_labels=paid.publisher.nunique(),
                units_labeled=int(paid[paid.publisher.notna()].units.sum()),
                positive_rows=a.lines.sum(),
                sold_sku_days=items.sales_days.sum(),
                sold_sku_weeks=a.q.gt(0).sum(),
                units=items.units.sum(),
                priced=items.priced.sum(),
                returns=items.returns.sum(),
                rub=items.rub.sum(),
                net_skus=a.loc[a.net_q > 0, "sku"].nunique(),
                net_days=a.net_days.sum(),
                net_positive_rows=a.net_lines.sum(),
                net_units=a.net_q.sum(),
                net_rub=a.net_rub.sum(),
            )
        )

    keep = x[x.scope.isin(["core", "extended"])]
    for label, g in [("broad", keep), ("core", keep[keep.scope == "core"])]:
        subset(label, g)
        subset(label + "_legacy", g[g.prior == 1])
        subset(label + "_added_labels", g[g.prior == 0])
        subset(label + "_v2_donor_only", g[(g.prior == 0) & (g.v2ref == 1)])
        subset(label + "_never_used", g[(g.prior + g.v2ref) == 0])
        for k, a in g.groupby("kind"):
            subset(label + "_" + k, a)
        subset(label + "_ex_sims", g[g.ip != "sims"])
    subset("mixed_excluded", x[x.scope == "mixed"])
    for label, g in keep.groupby("genre"):
        subset("genre_" + label, g)
    save(out, "coverage.csv")
    print(
        pd.DataFrame(out)
        .iloc[:10][
            ["group", "skus", "sold_skus", "units", "sold_sku_days", "net_days", "net_units"]
        ]
        .to_string(index=False)
    )
    return keep[keep.units > 0].copy()


def build(x, p):
    # Structural zeros mean no recorded sale in the sample, irrespective of channel availability.
    m = {}
    a = p[p.sku.isin(x.index) & p.week.lt(N_WEEKS)]
    for k in ["q", "rub", "stores", "returns", "sales_days"]:
        m[k] = np.zeros((len(x), N_WEEKS))
        m[k][x.index.get_indexer(a.sku), a.week.to_numpy()] = a[k].to_numpy()
    m["active"] = (m["q"] > 0).astype(float)
    m["net"] = m["q"] - m["returns"]
    x["week"] = (x.first_day // 7).astype(int)
    x["work_week"] = x.groupby("work").week.transform("min")
    x["work"] = x.work.astype(int)
    # Product categories identify platforms/formats. Genres come from titles and manual coding only.
    x["format"] = x.cat.where(~x.cat.isin([28, 29, 30]), 30)
    return m


def schedule(x, e):
    # Dates from the old ledger win over first sale. Never count both for the same work.
    e = e[e.event.isin(x.work)].copy()
    e["week"] = (pd.to_datetime(e.anchor) - START).dt.days // 7
    rows = []
    for r in e.itertuples():
        assert (x.loc[x.work == r.event, "ip"] == r.ip).all()
        rows.append(
            dict(
                ip=r.ip,
                work=r.event,
                t=r.week,
                source="dated",
                series_type="annual" if r.kind == "A" else "other",
                date=r.anchor,
                v2event=r.in_v2pairs,
                v2cohort=r.in_v2cohort,
            )
        )
    for r in x[~x.work.isin(e.event)].drop_duplicates("work").itertuples():
        rows.append(
            dict(
                ip=r.ip,
                work=r.work,
                t=r.work_week,
                source=r.kind,
                series_type="unverified",
                date="",
                v2event=0,
                v2cohort=0,
            )
        )
    ledger = pd.DataFrame(rows)
    assert not ledger.work.duplicated().any()
    ledger["priority"] = ledger.source.map({"dated": 0, "base": 1, "addon": 2, "pack": 3})
    ledger = ledger.sort_values(["ip", "t", "priority", "work"])
    first = ledger.drop_duplicates(["ip", "t"]).set_index(["ip", "t"])
    grouped = ledger.groupby(["ip", "t"])
    first["works"] = grouped.work.apply(lambda s: "|".join(map(str, s)))
    first["kinds"] = grouped.source.apply(lambda s: "|".join(sorted(set(s))))
    events = first.reset_index().copy()
    events["event"] = events.ip + "_" + events.t.astype(str)
    attrs = x.drop_duplicates("ip").set_index("ip")
    for f in ["scope", "genre", "publisher"]:
        events[f] = events.ip.map(attrs[f])
    save(ledger, "work_dates.csv")
    return events


def matching(x, m, events):
    # Same calendar week and manually coded genre. No outcome-based match tuning.
    ip = x.ip.to_numpy()
    ids = x.index.to_numpy()
    fmt = x.format.to_numpy()
    starts = x.week.to_numpy()
    base = x.kind.eq("base").to_numpy()
    genre = x.genre.to_numpy()
    work = x.work.to_numpy()
    pairs = []
    audit = []
    for e in events.itertuples():
        t = e.t
        row = dict(
            event=e.event,
            overlap=0,
            new_q=0,
            new_shops_max=0,
            focal_skus=0,
            matched_skus=0,
            control_pool=0,
        )
        audit.append(row)
        if t < 10 or t + 8 > N_WEEKS:
            row["status"] = "left_or_right_censored"
            continue
        new = (ip == e.ip) & np.isin(work, [int(i) for i in e.works.split("|")])
        near = events[(events.event != e.event) & events.t.between(t - 10, t + 7)]
        active = np.unique(near.ip)
        row["overlap"] = int(e.ip in active)
        row["new_q"] = int(m["q"][new, t : t + 4].sum())
        row["new_shops_max"] = int(m["stores"][new, t : t + 4].max())
        row["weeks_first_minus_anchor"] = int(starts[new].min() - t)
        old = (ip == e.ip) & base & ~new
        h = m["q"][:, t - 10 : t - 2].sum(1)
        # Age 8+ at end of baseline prevents partial histories appearing as mechanical growth.
        elig = base & (h > 0) & (starts <= t - 10)
        focus = np.flatnonzero(old & elig)
        row["focal_skus"] = len(focus)
        if not len(focus):
            row["status"] = "no_active_prior_base"
            continue
        all_series = ip == e.ip
        q = m["q"]
        for tag, mask in [
            ("incumbent", np.isin(np.arange(len(x)), focus)),
            ("series", all_series),
            ("entrant", new),
        ]:
            for when, sl in [("base", slice(t - 10, t - 2)), ("after", slice(t, t + 8))]:
                row[f"{tag}_{when}"] = int(q[mask, sl].sum())
                row[f"{tag}_rub_{when}"] = float(m["rub"][mask, sl].sum())
        possible = elig & (ip != e.ip) & (genre == e.genre) & ~np.isin(ip, active)
        refs = np.flatnonzero(possible)
        row["control_pool"] = len(np.unique(ip[refs]))
        if not len(refs):
            row["status"] = "no_unexposed_genre"
            continue
        row["status"] = "matched"
        r = m["rub"][:, t - 10 : t - 2].sum(1)
        f = {
            "volume": np.log1p(h),
            "price": np.log1p(r / np.maximum(h, 1)),
            "outlets": np.log1p(m["stores"][:, t - 10 : t - 2].sum(1)),
            "age": np.log1p(np.maximum(0, t - starts)),
            "trend": np.log1p(q[:, t - 6 : t - 2].sum(1)) - np.log1p(q[:, t - 10 : t - 6].sum(1)),
            "active": m["active"][:, t - 10 : t - 2].sum(1) / 8,
        }
        z = np.column_stack(list(f.values())) * [1, 1, 0.4, 0.5, 0.6, 1]
        for j in focus:
            d = np.sqrt(np.square(z[refs] - z[j]).sum(1) + 0.6 * (fmt[refs] != fmt[j]))
            seen = set()
            for r0 in np.argsort(d, kind="stable"):
                k = refs[r0]
                if ip[k] in seen:
                    continue
                seen.add(ip[k])
                pairs.append(
                    dict(
                        event=e.event,
                        sku=ids[j],
                        ref=ids[k],
                        donor=ip[k],
                        rank=len(seen),
                        same_format=int(fmt[j] == fmt[k]),
                        dist=d[r0],
                        t=t,
                        **{a + "_gap": v[j] - v[k] for a, v in f.items()},
                    )
                )
                if len(seen) == 3:
                    break
        row["matched_skus"] = len(focus)
    events = events.merge(pd.DataFrame(audit), on="event", validate="1:1")
    events["isolated_first"] = False
    # Retain the earliest matched proxy in each series and require disjoint [-10,+7] intervals.
    for _, series in events[(events.status == "matched") & (events.source != "dated")].groupby(
        "ip"
    ):
        end = -1
        for z in series.sort_values("t").itertuples():
            if z.t - 10 > end:
                events.at[z.Index, "isolated_first"] = True
                end = z.t + 7
    pairs = pd.DataFrame(pairs)
    save(events, "event_flow.csv")
    save(pairs, "neighbors.csv")
    print(events.groupby(["source", "status"]).size().unstack(fill_value=0).to_string())
    return events, pairs


# Relative to a fixed pre-event 8-week baseline. Endpoints are exclusive.
PERIODS = {
    "prior": (-18, -10),
    "lead": (-2, 0),
    "open": (0, 4),
    "later": (4, 8),
    "eight": (0, 8),
    "sixteen": (0, 16),
    "tail": (8, 24),
    "long": (0, 24),
}


def pair_metrics(x, m, pairs):
    j = x.index.get_indexer(pairs.sku)
    k = x.index.get_indexer(pairs.ref)
    t = pairs.t.to_numpy()
    w = x.week.to_numpy()
    slices = {key: np.pad(v.cumsum(1), ((0, 0), (1, 0))) for key, v in m.items()}
    frames = []
    for label, (a, b) in PERIODS.items():
        eligible = (t + a >= 0) & (t + b <= N_WEEKS) & (w[j] <= t + a) & (w[k] <= t + a)
        sub = pairs.loc[eligible].copy()
        sub["period"] = label
        week = t[eligible]
        prices = []
        for key, idx in [("a", j[eligible]), ("b", k[eligible])]:

            def total(field, lo, hi):
                mat = slices[field]
                return mat[idx, week + hi] - mat[idx, week + lo]

            scale = (b - a) / 8
            qty = total("q", a, b)
            base = total("q", -10, -2) * scale
            net = total("net", a, b)
            money = total("rub", a, b)
            money0 = total("rub", -10, -2) * scale
            p0 = money0 / base
            p = money / np.where(qty > 0, qty, np.nan)
            sub["trans_price_" + key] = p
            prices.append(p)
            for name, v in dict(
                grow=qty > base,
                netgrow=net > total("net", -10, -2) * scale,
                revenue=money > money0 + 0.0001,
                no_sale=qty == 0,
                log_change=np.log1p(qty) - np.log1p(base),
                q=qty,
                base=base,
                rub=money,
                rub0=money0,
                price=p,
                price0=p0,
                discount10=p <= 0.9 * p0,
                price_log=np.log(p / p0),
            ).items():
                sub[f"{name}_{key}"] = v.astype(float)
        # Price changes only for matched pairs with observed prices on both sides.
        good = np.isfinite(prices[0]) & np.isfinite(prices[1])
        sub["both"] = good.astype(float)
        for side in ("a", "b"):
            sub.loc[
                ~good, [f"{name}_{side}" for name in ["price", "price0", "discount10", "price_log"]]
            ] = np.nan
        frames.append(sub)
    return pd.concat(frames, ignore_index=True)


def bootstrap(g, v):
    blocks = pd.DataFrame(dict(g=g, total=v, count=1)).groupby("g")[["total", "count"]].sum()
    n = len(blocks)
    if n < 3:
        return [np.nan, np.nan]
    w = np.random.default_rng(SEED).multinomial(n, [1 / n] * n, size=4000)
    y = w @ blocks.to_numpy()
    return np.quantile(y[:, 0] / y[:, 1], [0.025, 0.975])


def summarize(events, long):
    out = []
    detail = []
    for method, condition in {
        "nearest": long["rank"].eq(1),
        "three": long["rank"].le(3),
        "exact_format": long["rank"].eq(1) & long.same_format.eq(1),
        "close": long["rank"].eq(1) & long.dist.le(1.5),
        "balanced": long["rank"].eq(1)
        & long.volume_gap.abs().le(np.log(2))
        & long.price_gap.abs().le(np.log(1.5))
        & long.trend_gap.abs().le(np.log(2)),
    }.items():
        a = long[condition].copy()
        # First average donors, then eligible old SKUs, then events.
        metrics = [c for c in a.columns if c.endswith(("_a", "_b"))] + [
            "both",
            "dist",
            "same_format",
        ]
        g = (
            a.groupby(["event", "period", "sku"])[metrics]
            .mean()
            .groupby(["event", "period"])
            .mean()
            .reset_index()
        )
        g = g.merge(events, on="event", validate="m:1")
        g["method"] = method
        detail.append(g)
        dated = g.source.eq("dated")
        observed = g.source.isin(["base", "addon", "pack"])
        core = g.scope.eq("core")
        secure = g.new_shops_max.ge(3) & g.new_q.ge(10)
        groups = {
            "dated": dated,
            "dated_annual": dated & g.series_type.eq("annual"),
            "dated_other": dated & g.series_type.eq("other"),
            "dated_core": dated & core,
            "dated_in_v2": dated & g.v2event.eq(1),
            "dated_outside_v2": dated & g.v2event.eq(0),
            "dated_aligned": dated & g.weeks_first_minus_anchor.abs().le(2),
            "first_seen": observed,
            "first_core": observed & core,
            "first_base": g.source.eq("base"),
            "first_addon": g.source.eq("addon"),
            "first_pack": g.source.eq("pack"),
            "first_ex_sims": observed & g.ip.ne("sims"),
            "first_multi": observed & secure,
            "first_base_multi": g.source.eq("base") & secure,
            "first_addon_multi": g.source.eq("addon") & secure,
            "first_isolated": observed & g.overlap.eq(0),
            "dated_isolated": dated & g.overlap.eq(0),
            "dated_ex_ea": dated & g.publisher.ne("electronic_arts"),
            "annual_ex_ea": dated & g.series_type.eq("annual") & g.publisher.ne("electronic_arts"),
            "annual_aligned": dated
            & g.series_type.eq("annual")
            & g.weeks_first_minus_anchor.abs().le(2),
            "annual_sold": dated & g.series_type.eq("annual") & g.new_q.gt(0),
            "other_aligned": dated
            & g.series_type.eq("other")
            & g.weeks_first_minus_anchor.abs().le(2),
            "other_sold": dated & g.series_type.eq("other") & g.new_q.gt(0),
            "first_disjoint": observed & g.isolated_first,
            "first_addon_disjoint": g.source.eq("addon") & g.isolated_first,
            "first_addon_ex_sims": g.source.eq("addon") & g.ip.ne("sims"),
            "first_addon_isolated": g.source.eq("addon") & g.overlap.eq(0),
            "first_incoming_label": observed
            & ~g.ip.isin(events.loc[events.source.eq("dated"), "ip"]),
            "annual_sports": dated & g.series_type.eq("annual") & g.genre.eq("sports"),
            "annual_other": dated & g.series_type.eq("annual") & g.genre.ne("sports"),
        }
        for label, sel in groups.items():
            for period, b in g[sel].groupby("period"):
                row = dict(
                    method=method,
                    sample=label,
                    period=period,
                    events=len(b),
                    ips=b.ip.nunique(),
                    publishers=b.publisher.nunique(),
                    median_dist=b.dist.median(),
                    same_format=b.same_format.mean(),
                    both=b.both.mean(),
                )
                for name in [
                    "grow",
                    "netgrow",
                    "revenue",
                    "no_sale",
                    "log_change",
                    "q",
                    "base",
                    "rub",
                    "rub0",
                    "price",
                    "price0",
                    "discount10",
                    "price_log",
                ]:
                    diff = b[name + "_a"] - b[name + "_b"]
                    row[name + "_old"] = b[name + "_a"].mean()
                    row[name + "_ref"] = b[name + "_b"].mean()
                    row[name + "_gap"] = diff.mean()
                    if name == "grow":
                        row["lo"], row["hi"] = bootstrap(b.ip, diff)
                row["priced_events"] = b.price_a.notna().sum()
                out.append(row)
    save(pd.concat(detail, ignore_index=True), "by_event.csv.gz")
    out = pd.DataFrame(out)
    save(out, "contrasts.csv")
    print(
        out[(out.method == "nearest") & (out.period == "eight")][
            [
                "sample",
                "events",
                "ips",
                "grow_old",
                "grow_ref",
                "grow_gap",
                "lo",
                "hi",
                "revenue_gap",
                "no_sale_gap",
                "price_log_gap",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )


def allocation(events, long):
    # Shares and level changes use totals over an event's catalogue, not fractions of SKU signs.
    e = events[events.status == "matched"].copy()
    rows = []
    for name, g in [
        ("dated", e[e.source == "dated"]),
        ("annual", e[e.series_type == "annual"]),
        ("other", e[e.series_type == "other"]),
        ("first_seen", e[e.source != "dated"]),
        ("base", e[e.source == "base"]),
        ("addon", e[e.source == "addon"]),
        ("pack", e[e.source == "pack"]),
    ]:
        for metric, prefix in [("units", ""), ("rub", "rub_")]:
            old_down = g["incumbent_" + prefix + "after"] < g["incumbent_" + prefix + "base"]
            series_up = g["series_" + prefix + "after"] > g["series_" + prefix + "base"]
            share = g["entrant_" + prefix + "after"] / g["series_" + prefix + "after"].replace(
                0, np.nan
            )
            frac = g["incumbent_" + prefix + "after"] / g["incumbent_" + prefix + "base"]
            rows.append(
                dict(
                    sample=name,
                    metric=metric,
                    events=len(g),
                    series=g.ip.nunique(),
                    labels=g.publisher.nunique(),
                    old_skus_sum=g.matched_skus.sum(),
                    old_down=old_down.sum(),
                    series_up=series_up.sum(),
                    both=(old_down & series_up).sum(),
                    nonzero_denominator=share.notna().sum(),
                    entrant_median=share.median(),
                    entrant_q25=share.quantile(0.25),
                    entrant_q75=share.quantile(0.75),
                    old_ratio_median=frac.median(),
                    v2pairs=g.v2event.sum(),
                    v2cohort=g.v2cohort.sum(),
                )
            )
    save(rows, "allocation.csv")
    # Do not call a lower realized price a posted discount.
    a = long[long["rank"].eq(1) & long.period.eq("eight")].merge(
        e[["event", "source", "series_type", "ip"]], on="event", validate="m:1"
    )
    assert len(a) == e.matched_skus.sum()
    a["price_flag"] = np.where(
        a.q_a.eq(0),
        "no_sale",
        np.where(a.trans_price_a.le(0.9 * a.rub0_a / a.base_a), "fall_10pct", "rest"),
    )
    a["sample"] = a.series_type.where(a.source == "dated", "first_" + a.source)
    stats = []
    for (name, flag), g in a.groupby(["sample", "price_flag"]):
        stats.append(
            dict(
                sample=name,
                price_group=flag,
                events=g.event.nunique(),
                ips=g.ip.nunique(),
                observations=len(g),
                grow=g.grow_a.mean(),
                revenue=g.revenue_a.mean(),
                volume_up_money_not_up=((g.grow_a == 1) & (g.revenue_a == 0)).sum(),
                price0_median=(g.rub0_a / g.base_a).median(),
                price_median=g.trans_price_a.median() if flag != "no_sale" else np.nan,
            )
        )
    save(stats, "prices.csv")
    balance = []
    for name, g in a.groupby("sample"):
        for feature in ["volume", "price", "outlets", "age", "trend", "active"]:
            gap = g[feature + "_gap"]
            balance.append(
                dict(
                    sample=name,
                    feature=feature,
                    observations=len(g),
                    mean_gap=gap.mean(),
                    median_gap=gap.median(),
                    median_abs_gap=gap.abs().median(),
                    p90_abs_gap=gap.abs().quantile(0.9),
                )
            )
    save(balance, "balance.csv")


def main():
    OUT.mkdir(exist_ok=True)
    x, p, e = read()
    x = coverage(x, p)
    m = build(x, p)
    events, pairs = matching(x, m, schedule(x, e))
    long = pair_metrics(x, m, pairs)
    summarize(events, long)
    allocation(events, long)
    from forecast import evaluate

    evaluate(x, m, save, bootstrap)


if __name__ == "__main__":
    main()
