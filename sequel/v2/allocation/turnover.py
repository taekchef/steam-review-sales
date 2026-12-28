"""Same-size comparisons of within-basket share movements in sales and activity."""
import numpy as np
import pandas as pd

from panel import load, history, save

WINDOWS = ['older', 'pre', 'open', 'post', 'late', 'year']


def baskets():
    p = load('results/peer_list.csv')
    j = load('results/joint_matches.csv')
    j = j.sort_values('distance').drop_duplicates(['block', 'peer'])
    j = j.rename(columns={'peer': 'other', 'publisher': 'pub', 'month': 't', 'distance': 'dist'})
    for measure in ['s', 'a']:
        v = p[(p.measure == measure) & (p.match == 'same_publisher')].copy()
        v = v.sort_values('dist').drop_duplicates(['launch', 'other'])
        yield measure, 'separate', v
        fields = {}
        for win in WINDOWS + ['base']:
            fields[f'{measure}_{win}'] = 'own_' + win
            fields[f'ref_{measure}_{win}'] = 'peer_' + win
        yield measure, 'joint', j.rename(columns=fields)


def share(v, g):
    totals = v.groupby(g).transform('sum')
    # An incomplete or zero-volume portfolio has no measurable composition.
    complete = v.notna().groupby(g).transform('all')
    return v / totals.where(complete & (totals > 0))


def tv(x, y, g):
    return (share(x, g) - share(y, g)).abs().groupby(g).sum(min_count=1) / 2.


def prior_year(v, raw, field, related):
    t = (v.t.str[:4].astype(int) - 1970) * 12 + v.t.str[5:].astype(int) - 1
    free = pd.Series(True, index=v.index)
    results = {}
    for tag, old in [('own', v.old), ('peer', v.other)]:
        f = pd.DataFrame(dict(old=old, t=t))
        h = history(raw, f, field, [9, 10, 11, 14, 15, 16])
        earlier = h[[16, 15, 14]].mean(axis=1, skipna=False)
        later = h[[11, 10, 9]].mean(axis=1, skipna=False)
        results[tag] = tv(earlier, later, v.launch)
        # Exclude detected series-related releases for either portfolio in the earlier comparison.
        free &= pd.Series([not any(k in related.get(i, set()) for k in range(ti - 16, ti - 8))
                           for i, ti in zip(old, t)], index=v.index)
    return pd.DataFrame(results), free.groupby(v.launch).all()


def detail(v, raw, field, related):
    v = v[v.groupby('launch').old.transform('size') >= 2].copy()
    assert not v.duplicated(['launch', 'old']).any()
    assert not v.duplicated(['launch', 'other']).any()
    assert all(set(r.old).isdisjoint(r.other) for _, r in v.groupby('launch'))
    g = v.launch
    d = v.groupby('launch').agg(n=('old', 'size'), pub=('pub', 'first'), date=('t', 'first'),
                                block=('block', 'first'), max_distance=('dist', 'max'))
    d['base_difference'] = tv(v.own_base, v.peer_base, g)
    past, free = prior_year(v, raw, field, related)
    d['no_prior_release'] = free
    for tag in ['own', 'peer']:
        start, stop = v[tag + '_base'], v[tag + '_post']
        assert (start > 0).all()
        d[tag + '_mixed'] = ((stop - start).groupby(g).max() > 1e-7) & (
            (stop - start).groupby(g).min() < -1e-7)
        d[tag + '_dispersion'] = (np.log1p(stop) - np.log1p(start)).groupby(g).std(ddof=0)
        for win in WINDOWS:
            d[tag + '_' + win] = tv(start, v[tag + '_' + win], g)
        d[tag + '_previous'] = past[tag]
        d[tag + '_difference'] = d[tag + '_post'] - past[tag]
    return d


def stats(d, metric, scope, unit='launch'):
    a = d[['own_' + metric, 'peer_' + metric]].dropna().astype(float)
    if len(a) < 2:
        return None
    pairs = d.n.loc[a.index].sum()
    n_events = len(a)
    pub = d.pub.loc[a.index]
    if unit == 'block':
        block = d.block.loc[a.index]
        a = a.groupby(block).mean()
        pub = pub.groupby(block).first()
    diff = a.iloc[:, 0] - a.iloc[:, 1]
    stats = diff.groupby(pub).agg(['sum', 'size'])
    rng = np.random.default_rng(112)
    boot = rng.multinomial(len(stats), np.ones(len(stats)) / len(stats), size=4000)
    draws = (boot @ stats['sum'].to_numpy()) / (boot @ stats['size'].to_numpy())
    lo, hi = np.quantile(draws, [.025, .975])
    return dict(scope=scope, metric=metric, weighting=unit, events=n_events, pairs=pairs,
                units=len(a), clusters=len(stats), own=a.iloc[:, 0].mean(),
                peer=a.iloc[:, 1].mean(), delta=diff.mean(), lo=lo, hi=hi,
                higher=(diff > 1e-7).sum(), lower=(diff < -1e-7).sum())


def main():
    related = load('results/named_events.csv')
    related = related[related.rel.isin(['registry', 'title_company'])].copy()
    related['t'] = (related.date.str[:4].astype(int)-1970)*12 + related.date.str[5:].astype(int)-1
    index = related.groupby('old').t.agg(set).to_dict()
    prior_key, raw = None, None
    records, details = [], []
    for measure, source, v in baskets():
        if prior_key != measure:
            raw, field = ((load('data/steam_all.csv.gz'), 'units30') if measure == 's'
                          else (load('data/activity_all.csv.gz'), 'mean'))
            prior_key = measure
        d = detail(v, raw, field, index)
        if measure == 's' and source == 'separate':
            assert len(d) == 244 and d.own_mixed.sum() == d.peer_mixed.sum() == 111
        d['measure'], d['source'] = measure, source
        details.append(d.reset_index())
        balanced = d.dropna(subset=[x + '_' + y for x in ['own', 'peer'] for y in WINDOWS])
        for scope, subset in [
                ('all', d), ('balanced', balanced), ('before_2021', d[d.date < '2021-01']),
                ('from_2021', d[d.date >= '2021-01']), ('close', d[d.max_distance <= 1]),
                ('base_tv_le_10', d[d.base_difference <= .10]), ('n_ge_3', d[d.n >= 3]),
                ('prior_no_detected_launch', d[d.no_prior_release]),
                ('no_top5_by_events', d[~d.pub.isin(d.pub.value_counts().head(5).index)])]:
            tests = [(k, 'launch') for k in WINDOWS + ['mixed', 'dispersion', 'previous', 'difference']]
            if scope == 'all':
                tests.append(('post', 'block'))
            for metric, unit in tests:
                row = stats(subset, metric, scope, unit)
                if row is not None:
                    records.append(dict(measure=measure, source=source, **row))
    result = pd.DataFrame(records)
    save(result, 'turnover')
    save(pd.concat(details), 'turnover_events')
    print(result[result.scope.eq('all') & result.metric.isin(['post', 'difference'])].round(4).to_string(index=False))


if __name__ == '__main__':
    main()
