"""Construct old-title cohorts without filtering on future quantities."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / 'restored'
OUT = HERE / 'results'


def source(archive, suffix):
    with ZipFile(BASE / archive) as f:
        (name,) = [path for path in f.namelist() if path.endswith(suffix)]
        return pd.read_csv(BytesIO(f.read(name)), low_memory=False,
                           compression='gzip' if suffix.endswith('.gz') else None)


def load(suffix):
    return source('第11组-多市场研究复算包.zip', suffix)


def save(table, name):
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT / (name + '.csv'), encoding='utf-8-sig', float_format='%.12g',
                 index=False, lineterminator='\n')


def cohort():
    full = load('results/named_events.csv')
    meta = load('data/games_all.csv.gz').set_index('id')
    u = full.loc[full.rel.isin(['registry', 'title_company']) &
                 full.s_base.gt(0) & full.date.le('2024-06')].copy()
    assert len(u) == 2707 and u.launch.nunique() == 1380
    u = u[u.groupby('launch').old.transform('size') >= 2].copy()
    u = u.sort_values(['date', 'launch', 'old']).reset_index(drop=True)
    assert len(u) == 1833 and u.launch.nunique() == 506
    assert not u.duplicated(['launch', 'old']).any()
    assert u.s_post.notna().all() and u.s_post.ge(0).all()
    u['year'] = u.date.str[:4].astype(int)
    u['t'] = u.launch.map(meta.t)
    assert (u.t == (u.year - 1970) * 12 + u.date.str[-2:].astype(int) - 1).all()
    u['age'] = u.t - u.old.map(meta.t)
    u['pub'] = u.publisher.fillna('unknown')
    u['split'] = u.pub.map(lambda p: int(sha256(p.encode()).hexdigest()[:10], 16) % 5)
    u['registry'] = u.rel.eq('registry').astype(int)
    u['n'] = u.groupby('launch').old.transform('size')
    u['base_total'] = u.groupby('launch').s_base.transform('sum')
    u['weight'] = u.s_base / u.base_total
    u['total'] = u.groupby('launch').s_post.transform('sum')
    u['target_share'] = u.s_post / u.total.where(u.total > 0)
    return u, meta


def group_keys(d, meta):
    ids = set(d.launch) | set(d.old)
    m = meta.loc[sorted(ids)]
    pubs = set('|'.join(m.pub.dropna()).split('|')) - {''}
    ips = set(m.known_ip.dropna())
    return ids, pubs, ips


def folds(u, meta):
    pools = {code: group_keys(g, meta) for code, g in u.groupby('launch')}
    for (year, hold), test in u[u.year >= 2017].groupby(['year', 'split']):
        end = (year - 1970) * 12 - 2
        prior = u[(u.split != hold) & (u.t + 3 <= end)]
        test_keys = group_keys(test, meta)
        keep = [code for code in prior.launch.unique()
                if all(a.isdisjoint(b) for a, b in zip(pools[code], test_keys))]
        train = prior[prior.launch.isin(keep)]
        overlap = [len(a & b) for a, b in zip(group_keys(train, meta), test_keys)]
        assert not any(overlap) and set(train.pub).isdisjoint(test.pub)
        assert (train.t + 3).max() <= end and len(keep) >= 24
        log = dict(test_year=year, fold=hold, eligible_prior=prior.launch.nunique(),
                   train_events=len(keep), train_items=len(train), test_events=test.launch.nunique(),
                   test_items=len(test), train_last_end=str(pd.Period('1970-01') + int(train.t.max()) + 3),
                   overlap_ids=overlap[0], overlap_publishers=overlap[1], overlap_ip=overlap[2])
        yield train, test, log


def history(table, u, column, lags):
    x = table.set_index(['id', 't'])[column]
    assert x.index.is_unique and min(lags) >= 2
    return pd.DataFrame({lag: x.reindex(pd.MultiIndex.from_arrays(
        [u.old, u.t - lag])).to_numpy() for lag in lags}, index=u.index)


def features(u, meta):
    s = history(load('data/steam_all.csv.gz'), u, 'units30', range(2, 14))
    a = history(load('data/activity_all.csv.gz'), u, 'mean', range(2, 8))
    quotes = source('第11组-外部训练与真实销量检验.zip', 'data/quotes.csv.gz')
    q = history(quotes, u, 'usd', range(2, 14))
    assert s[[2, 3, 4]].notna().all().all()
    np.testing.assert_allclose(s[[2, 3, 4]].mean(axis=1), u.s_base, rtol=1e-8)
    f = pd.DataFrame(index=u.index)
    f['base'] = np.log1p(u.s_base)
    f['share'] = u.weight
    f['n'] = np.log(u.n)
    f['base_total'] = np.log1p(u.base_total)
    f['trend'] = np.log1p(s[2]) - np.log1p(s[4])
    f['last'] = np.log1p(s[2]) - f.base
    f['past_n'] = s.count(axis=1)
    f['prev'] = np.log1p(s[[5, 6, 7]].mean(axis=1)) - f.base
    f['annual'] = np.log1p(s.mean(axis=1)) - f.base
    f['median'] = np.log1p(s.median(axis=1)) - f.base
    f['volatility'] = np.log1p(s).std(axis=1)
    f['prior_season'] = np.log1p(s[[9, 10, 11]].mean(axis=1, skipna=False)) - f.base
    f['zero_freq'] = s.eq(0).sum(axis=1) / f.past_n
    phi = 2 * np.pi * (u.t % 12) / 12
    f['sin'] = np.sin(phi)
    f['cos'] = np.cos(phi)
    for label, window in [('high_base', [-4, -3, -2]), ('high_post', [1, 2, 3])]:
        f[label] = sum((u.t + lag).mod(12).isin([5, 11]).astype(float) for lag in window)
    core = f.columns.tolist()
    f['age'] = np.log1p(u.age)
    f['youngest'] = u.age.eq(u.groupby('launch').age.transform('min')).astype(float)
    f['relative_age'] = f.age - f.age.groupby(u.launch).mean().reindex(u.launch).to_numpy()
    life = f.columns.tolist()
    f['active'] = np.log1p(a[[2, 3, 4]].mean(axis=1, skipna=False))
    f['activity_trend'] = np.log1p(a[2]) - np.log1p(a[4])
    f['activity_prev'] = np.log1p(a[[5, 6, 7]].mean(axis=1)) - f.active
    f['activity_vs_sales'] = f.active - f.base
    f['has_activity'] = f.active.notna().astype(float)
    play = f.columns.tolist()
    f['price'] = np.log1p(q[[2, 3, 4]].mean(axis=1, skipna=False))
    f['price_ratio'] = f.price - np.log1p(q.max(axis=1))
    f['price_vol'] = np.log1p(q).std(axis=1).where(f.price.notna())
    f['has_price'] = f.price.notna().astype(float)
    price = f.columns.tolist()
    f['same_dev'] = u.same_dev
    f['same_pub'] = u.same_pub
    f['registry'] = u.registry
    f['version'] = u.kind.eq('new_version').astype(float)
    f['extra'] = u.kind.eq('episode_or_extra').astype(float)
    f['numbered'] = u.kind.eq('numbered').astype(float)
    genres = meta.genres.fillna('').map(lambda s: set(s.split('|')) - {''})
    f['genre_similarity'] = [len(g & h) / len(g | h) if g and h else np.nan
                             for g, h in zip(u.old.map(genres), u.launch.map(genres))]
    full = f.columns.tolist()
    # Separate retrospective experiment. Manual coding dates are not point-in-time.
    # Do not assign labels to ambiguous months with multiple launches for one IP.
    key = u.launch.map(meta.known_ip) + '|' + u.date
    unique = u.launch.groupby(key).transform('nunique').eq(1)
    for src in ['steam_play', 'steam_story']:
        d = load('data/' + src + '.csv.gz').set_index(['launch', 'games'])
        assert d.index.is_unique
        rows = d.reindex(pd.MultiIndex.from_arrays([key, u.old]))
        rows.index = u.index
        for c in rows:
            f[c] = rows[c].where(unique)
    coded = f.columns.tolist()
    # Zero after centering represents no measured trend, absence of coverage is flagged.
    f['missing_older'] = f.prev.isna().astype(float)
    f['missing_season'] = f.prior_season.isna().astype(float)
    for columns in [core, life, play, price, full, coded]:
        columns.extend(['missing_older', 'missing_season'])
    f['missing_genre'] = f.genre_similarity.isna().astype(float)
    for columns in [full, coded]:
        columns.append('missing_genre')
    manual = ['plot_direct', 'plot_link', 'play_close', 'substitute_native']
    for c in manual:
        f['known_' + c] = f[c].notna().astype(float)
        coded.append('known_' + c)
    # Static, non-fitted imputations preserve the same coverage across ablations.
    f = f.fillna(0.0)
    n = u.groupby('launch').size()
    z = f[full].groupby(u.launch).mean()
    z['hhi'] = u.weight.pow(2).groupby(u.launch).sum()
    z['age_min'] = f.age.groupby(u.launch).min()
    z['age_spread'] = f.age.groupby(u.launch).max() - z.age_min
    z['n'] = np.log(n)
    for col in ['trend', 'last', 'prev', 'annual', 'age', 'price_ratio', 'active']:
        z['weighted_' + col] = (f[col] * u.weight).groupby(u.launch).sum()
    # Seasonal benchmark falls back to the 3-month base if any prior-year month is missing.
    proxies = pd.DataFrame(dict(recent=s[2], trailing=s.mean(axis=1),
                                seasonal=s[[9, 10, 11]].mean(axis=1, skipna=False).fillna(u.s_base)))
    assert np.isfinite(f.to_numpy()).all() and np.isfinite(z.to_numpy()).all()
    return f, z, proxies, dict(core=core, life=life, play=play, price=price, full=full, coded=coded)
