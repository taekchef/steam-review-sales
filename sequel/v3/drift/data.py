"""Materialise decisions already made in V2. Never fit or modify the prediction rules."""
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1] / 'v2'
PANEL = V2 / 'forecast'
ARCHIVE = HERE.parents[1] / 'restored' / '第11组-多市场研究复算包.zip'
OUT = HERE / 'results'
TOL = 1e-10


def save(d, name):
    OUT.mkdir(exist_ok=True)
    kwargs = dict(compression={'method': 'gzip', 'mtime': 0}) if name.endswith('.gz') else {}
    pd.DataFrame(d).to_csv(OUT / name, index=False, float_format='%.11g', encoding='utf-8-sig',
                           lineterminator='\n', **kwargs)


def archived(suffix):
    with ZipFile(ARCHIVE) as z:
        (full,) = [n for n in z.namelist() if n.endswith('/' + suffix)]
        return pd.read_csv(z.open(full), compression='gzip' if suffix.endswith('.gz') else None,
                           low_memory=False)


def samples():
    online = pd.read_csv(PANEL / 'pred_activity.csv.gz')
    sales = pd.read_csv(PANEL / 'pred_sales.csv.gz')
    joint = pd.read_csv(PANEL / 'pred_both.csv.gz')
    a, s = [joint[joint.task.eq(k)].copy() for k in ['a_open', 's_open']]
    assert set(a.block) == set(s.block)
    # Retain the original 295 decisions under their archived, less restrictive split as a bridge.
    old = archived('results/forecast.csv')
    old['blend_history'] = (old.history + old.tree_history) / 2.
    old['blend_family'] = old.blend
    old['y'] = old.actual
    old['t'] = (old.date.str[:4].astype(int) - 1970) * 12 + old.date.str[-2:].astype(int) - 1
    return dict(activity=online, sales=sales, both_a=a, both_s=s,
                legacy_a=old[old.task == 'a_open'].copy(), legacy_s=old[old.task == 's_open'].copy())


def lag(z, value, lags):
    idx = [pd.MultiIndex.from_arrays([z.old, z.t - h]) for h in lags]
    return np.column_stack([value.reindex(key).to_numpy() for key in idx])


def market_index(panel, column, skip):
    """Equal-title contemporaneous growth fraction outside all candidate IDs. Ex post only."""
    f = panel[~panel.id.isin(skip)].copy()
    f = f[f.t.ge(560)].rename(columns={'id': 'old'})
    y = f.set_index(['old', 't'])[column]
    base = lag(f, y, (2, 3, 4)).mean(axis=1)
    f = f[base > 0].copy()
    f['up'] = (f[column] > base[base > 0] + 1e-7).astype(float)
    return f.groupby('t').up.agg(['size', 'mean'])


def enrich(d, m, games, p, price):
    """Construct pre-release strata, plus explicitly separated post-event diagnostics."""
    d = d.copy()
    h = lag(d, p, (2, 3, 4))
    base = h.mean(axis=1)
    assert np.isfinite(base).all() and (base > 0).all()
    if 'base_size' in d:
        np.testing.assert_allclose(d.base_size, base, rtol=1e-7)
        actual = lag(d, p, (0,))[:, 0]
        assert np.array_equal(np.isfinite(actual), d.y.notna())
        np.testing.assert_array_equal((actual > d.base_size + 1e-7)[d.y.notna()], d.y.dropna())
    d['size_log'] = np.log1p(base)
    d['slope'] = np.log1p(h[:, 0]) - np.log1p(h[:, 2])
    d['vol'] = np.log1p(h).std(axis=1)
    d['age'] = d.t - d.old.map(games.t)
    d['age_log'] = np.log1p(d.age)
    d['genre'] = d.old.map(games.genres).fillna('').str.split('|', regex=False)
    for k in ('Action', 'Adventure', 'RPG', 'Strategy', 'Simulation', 'Indie'):
        d[k.lower()] = d.genre.map(lambda tags: int(k in tags))
    d['early_release'] = np.nan
    d['registry'] = d.old.map(games.known_ip).notna().astype(int)
    if 'launch' in d:
        d['early_release'] = d.launch.map(games.date_mismatch).astype(float)
        d['registry'] *= d.old.map(games.known_ip).eq(d.launch.map(games.known_ip)).astype(int)
    else:
        d['registry'] = d.grade.eq(4).astype(int)
    d['numbered'] = d.kind.eq('numbered').astype(float)
    d['edition'] = d.kind.isin(['new_version', 'episode_or_extra']).astype(float)
    # Only for descriptive tables: a cut is >= 10% below that game's own base-month mean.
    quotes = lag(d, price, (0, 2, 3, 4))
    change = quotes[:, 0] / quotes[:, 1:].mean(axis=1)
    d['cut'] = np.where(np.isfinite(change), (change <= .9).astype(float), np.nan)
    d['measure'] = m
    return d


def decisions(d, sample, market):
    f = d.groupby('block')
    z = f.agg(publisher=('publisher', 'first'), date=('date', 'first'), t=('t', 'first'),
              n=('old', 'size'), k=('fam', 'sum'), obs=('y', 'count'),
              uniform=('y', 'mean'), best=('y', 'max'), worst=('y', 'min'))
    z['sample'] = sample
    z['late'] = z.date.ge('2021-01').astype(int)
    z['year'] = z.date.str[:4].astype(int)
    z['complete'] = z.n.eq(z.obs)
    z['market_up'] = z.t.map(market['mean'])
    z['market_n'] = z.t.map(market['size'])
    z['mixed'] = (z.best != z.worst).astype(int)
    z['log_n'] = np.log(z.n)
    z['log_k'] = np.log(z.k)
    z['share'] = z.k / z.n
    z['season_x'] = np.sin(2*np.pi*(z.t % 12)/12)
    z['season_y'] = np.cos(2*np.pi*(z.t % 12)/12)
    z['sale_month'] = z.t.mod(12).isin([5, 11]).astype(int)
    h, a = d['blend_history'], d['blend_family']
    z['brier_gain'] = ((h - d.y)**2 - (a - d.y)**2).groupby(d.block).mean()
    z['lift'] = (a - h).where(d.fam.eq(1)).groupby(d.block).mean()
    z['outside_lift'] = (a - h).where(d.fam.eq(0)).groupby(d.block).mean()
    one, zero = d[d.fam == 1], d[d.fam == 0]
    for prefix, sub in [('member', one), ('outside', zero)]:
        variables = ['y', 'size_log', 'age_log', 'slope', 'vol', 'cut']
        if prefix == 'member':
            variables.extend(['action', 'adventure', 'rpg', 'strategy', 'simulation', 'indie',
                              'numbered', 'edition', 'registry', 'early_release'])
        z = z.join(sub.groupby('block')[variables].mean().add_prefix(prefix + '_'))
    # Every ensemble maximum in these files is unique, including within each arm.
    for tag, part in [('', d), ('_m', one), ('_o', zero)]:
        for key, label in [('hist', 'blend_history'), ('series', 'blend_family')]:
            top = part[part[label] >= part.groupby('block')[label].transform('max') - TOL]
            assert top.block.nunique() == len(top) == len(z)
            cols = ['old', 'fam', 'y', label, 'cut', 'age', 'size_log', 'slope']
            z = z.join(top.set_index('block')[cols].rename(
                columns={label: 'p'}).add_prefix(key + tag + '_'))
    z['margin'] = z.hist_o_p - z.hist_m_p
    z['new_margin'] = z.series_m_p - z.series_o_p
    z['switch'] = z.hist_old.ne(z.series_old)
    z['into'] = z.hist_fam.eq(0) & z.series_fam.eq(1)
    z['way'] = np.select([~z['switch'], z.into, z.hist_fam.gt(z.series_fam),
                          z.hist_fam.eq(1)], ['stay', 'into', 'out', 'within'], default='outside')
    z['gain'] = z.series_y - z.hist_y
    z['win'] = z.gain.gt(0).astype(int)
    z['loss'] = z.gain.lt(0).astype(int)
    # If both models choose the same title, the difference is exactly zero even if y is unknown.
    z['lower'] = (z.series_y.fillna(0) - z.hist_y.fillna(1)).where(z['switch'], 0.)
    z['upper'] = (z.series_y.fillna(1) - z.hist_y.fillna(0)).where(z['switch'], 0.)
    assert z.lower.le(z.upper).all() and (z.k.gt(0) & z.k.lt(z.n)).all()
    z['m_minus_o'] = z.member_y - z.outside_y
    z['o_selection'] = z.hist_o_y - z.outside_y
    z['m_vs_best'] = z.member_y - z.hist_o_y
    z['hist_residual'] = z.hist_o_y - z.hist_y
    z['series_residual'] = z.series_y - z.member_y
    return z.reset_index()


def build():
    source = samples()
    games = archived('data/games_all.csv.gz').set_index('id')
    quotes = pd.read_csv(V2 / 'pricing' / 'us.csv.gz')
    price = quotes[quotes.conflict.eq(0)].set_index(['id', 't']).usd
    skip = set().union(*(set(d.old) for d in source.values()),
                       *(set(d.launch) for d in source.values() if 'launch' in d))
    summaries, context = [], []
    for m, stem, field in [('a', 'activity_all', 'mean'), ('s', 'steam_all', 'units30')]:
        raw = archived('data/' + stem + '.csv.gz')
        series = raw.set_index(['id', 't'])[field]
        idx = market_index(raw, field, skip)
        context.append(idx.reset_index().assign(measure=m))
        for sample, u in source.items():
            if u.task.iat[0] != m + '_open':
                continue
            g = enrich(u, m, games, series, price)
            summaries.append(decisions(g, sample, idx))
    all_rows = pd.concat(summaries, ignore_index=True)
    assert not all_rows.duplicated(['sample', 'block']).any()
    assert all_rows.market_up.notna().all()
    save(pd.concat(context, ignore_index=True), 'market.csv')
    save(all_rows, 'all_blocks.csv.gz')
    return source, all_rows
