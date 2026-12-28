"""Transfer a sales-only model from other publishers' ordinary months."""
from hashlib import sha256

import numpy as np
import pandas as pd

from panel import load, group_keys, history, save, HERE


def individual_features(d, s):
    """All inputs are observed by t-2, except the assumed publication month and release date."""
    x = pd.DataFrame(index=d.index)
    x['sales'] = np.log1p(d.s_base)
    x['age'] = np.log1p(d.age)
    x['trend'] = np.log1p(s[2]) - np.log1p(s[4])
    x['latest'] = np.log1p(s[2]) - x.sales
    x['observed'] = s.count(axis=1)
    x['stdev'] = np.log1p(s).std(axis=1)
    x['zero'] = s.eq(0).sum(axis=1) / x.observed
    x['typical'] = np.log1p(s.median(axis=1)) - x.sales
    x['past_mean'] = np.log1p(s.mean(axis=1)) - x.sales
    x['prev'] = np.log1p(s[[5, 6, 7]].mean(axis=1)) - x.sales
    x['last_season'] = np.log1p(s[[9, 10, 11]].mean(axis=1, skipna=False)) - x.sales
    x['season_missing'] = x.last_season.isna().astype(int)
    for lag in range(2, 14):
        x[f'ratio_{lag}'] = np.log1p(s[lag]) - x.sales
    x['calendar'] = d.t % 12
    for label, window in [('high_base', [-4, -3, -2]), ('high_post', [1, 2, 3])]:
        x[label] = sum((d.t + lag).mod(12).isin([5, 11]).astype(int) for lag in window)
    return x.fillna(0.)



def price_features(d, q):
    """Only month -13 through -2. Drop months with conflicting quotes for this test."""
    px = history(q, d, 'usd', range(2, 14))
    cut = history(q, d, 'cut', range(2, 14))
    frac = history(q, d, 'share', range(2, 14))
    base = px[[2, 3, 4]].mean(axis=1, skipna=False)
    seasonal = cut[[9, 10, 11]].mean(axis=1, skipna=False)
    f = pd.DataFrame(index=d.index)
    f['us_covered'] = base.notna().astype(float)
    f['us_count'] = px.count(axis=1)
    f['us_season_known'] = seasonal.notna().astype(float)
    f['us_base'] = np.log1p(base)
    f['us_ratio'] = base / px.max(axis=1)
    f['us_volatility'] = np.log1p(px).std(axis=1)
    f['us_cut'] = cut[[2, 3, 4]].mean(axis=1, skipna=False)
    f['us_last_cut'] = cut[2]
    f['us_frequency'] = frac[[2, 3, 4]].mean(axis=1, skipna=False)
    f['us_typical_cut'] = cut.mean(axis=1)
    f['us_typical_frequency'] = frac.mean(axis=1)
    f['us_season_cut'] = seasonal
    return f.fillna(0.)


def external(u, m, forecast):
    # All 1,380 broad-panel events (single and multi-title) are blacklisted, training years too.
    roster = load('results/named_events.csv')
    roster = roster[roster.rel.isin(['registry', 'title_company']) &
                    roster.s_base.gt(0) & roster.date.le('2024-06')]
    ids, firms, ips = group_keys(roster, m)
    assert len(roster) == 2707 and roster.launch.nunique() == 1380
    assert set(u.old) <= ids and set(u.launch) <= ids
    raw = load('data/steam_all.csv.gz')
    meta = m[m.index.isin(raw.id) & ~m.index.isin(ids) & m.pub.notna() & ~m.known_ip.isin(ips)]
    allowed = meta[meta.pub.str.split('|', regex=False).map(lambda p: firms.isdisjoint(p))]
    assert ids.isdisjoint(allowed.index) and ips.isdisjoint(allowed.known_ip.dropna())
    assert firms.isdisjoint('|'.join(allowed.pub).split('|'))
    # One possible origin every four months, fixed per game; three-month labels never overlap.
    d = raw[raw.id.isin(allowed.index)][['id', 't']].rename(columns={'id': 'old'}).copy()
    d['t'] += 2
    d['age'] = d.t - d.old.map(allowed.t)
    # Steam app identifiers disproportionately end in zero, so distribute origins by a digest.
    offsets = {i: sha256(str(i).encode()).digest()[0] % 4 for i in allowed.index}
    d = d[d.t.mod(4).eq(d.old.map(offsets)) & (d.age >= 1) & (d.t + 3 <= (2024 - 1970) * 12 - 2)]
    d = d.sort_values(['old', 't']).reset_index(drop=True)
    h = history(raw, d, 'units30', range(2, 14))
    d['s_base'] = h[[2, 3, 4]].mean(axis=1, skipna=False)
    values = raw.set_index(['id', 't']).units30
    targets = np.column_stack([values.reindex(pd.MultiIndex.from_arrays(
        [d.old, d.t + lag])).to_numpy() for lag in [1, 2, 3]])
    d['s_post'] = targets.mean(axis=1)
    d = d[d.s_base.gt(0) & d.s_post.notna()].copy()
    assert d.groupby('old').t.diff().dropna().ge(4).all()
    d['publisher'] = d.old.map(allowed.pub).str.split('|', regex=False).str[0]
    assert d.t.mod(12).nunique() == 12
    x = individual_features(d, h.loc[d.index])
    xx = individual_features(u, history(raw, u, 'units30', range(2, 14)))
    assert x.columns.equals(xx.columns)
    quotes = pd.read_csv(HERE.parent / 'pricing' / 'us.csv.gz')
    q = quotes[quotes.conflict == 0]
    px, pxx = price_features(d, q), price_features(u, q)
    xq, xxq = x.join(px), xx.join(pxx)
    coverage = x.columns.tolist() + ['us_covered', 'us_count', 'us_season_known']
    logs, rows = [], []
    for year, test in u[u.year >= 2017].groupby('year'):
        out = pd.DataFrame(index=test.index)
        complete = d[d.t + 3 <= (year - 1970) * 12 - 2]
        # Steam IDs often end in 0. Deterministic sampling must vary on the entire ID.
        tenth = complete[((complete.old * 2654435761) % 4294967296) < 429496730]
        for model, sample in [('transfer', complete), ('transfer_tenth', tenth)]:
            out[model] = forecast(
                x.loc[sample.index].to_numpy(), xx.loc[test.index].to_numpy(),
                sample.s_base.to_numpy(), sample.s_post.to_numpy(),
                test.s_base.to_numpy(), np.ones(len(sample)))
            logs.append(dict(test_year=year, model=model, train_rows=len(sample),
                             train_titles=sample.old.nunique(),
                             train_has_us=px.loc[sample.index, 'us_covered'].sum(),
                             test_has_us=pxx.loc[test.index, 'us_covered'].sum(), train_publishers=sample.publisher.nunique(),
                             latest_label=str(pd.Period('1970-01') + int(sample.t.max()) + 3),
                             overlap_ids=0, overlap_publishers=0, overlap_ip=0,
                             test_events=test.launch.nunique(), test_pairs=len(test)))
        for model, fields in [('transfer_coverage', coverage), ('transfer_us', list(xq))]:
            out[model] = forecast(
                xq.loc[complete.index, fields].to_numpy(), xxq.loc[test.index, fields].to_numpy(),
                complete.s_base.to_numpy(), complete.s_post.to_numpy(),
                test.s_base.to_numpy(), np.ones(len(complete)))
        rows.append(out)
    save(pd.DataFrame(logs), 'transfer_folds')
    return pd.concat(rows), xx, pxx
