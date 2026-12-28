"""Paired changes and period contrasts. Units are publisher months, never raw titles."""
import numpy as np
import pandas as pd

from data import save


NBOOT = 5000
LEVELS = ['n', 'k', 'share', 'market_up', 'uniform', 'mixed', 'best', 'worst', 'member_y',
          'outside_y', 'hist_m_y', 'hist_o_y', 'series_m_y', 'series_o_y', 'hist_y', 'series_y',
          'gain', 'brier_gain', 'switch', 'into', 'hist_fam', 'series_fam', 'win', 'loss',
          'margin', 'new_margin', 'lift', 'outside_lift', 'm_minus_o', 'o_selection',
          'm_vs_best', 'hist_residual', 'series_residual', 'member_age_log', 'member_size_log']


def draws(d, values, cluster, weights=None):
    """Resample whole clusters jointly across periods to retain shared publishers."""
    w = np.ones(len(d)) if weights is None else np.asarray(weights)
    side = d.late.to_numpy()
    v = np.asarray(values, dtype=float)
    if v.ndim == 1:
        v = v[:, None]
    assert np.isfinite(v).all()
    key = pd.factorize(cluster)[0]
    counts = key.max() + 1
    rng = np.random.default_rng(20261228)
    repeats = rng.multinomial(counts, np.full(counts, 1/counts), size=NBOOT).astype(float)
    pair = []
    for s in [0, 1]:
        obs = (side == s) * w
        x = np.column_stack([obs, v * obs[:, None]])
        g = np.zeros((counts, x.shape[1]))
        np.add.at(g, key, x)
        r = repeats @ g
        pair.append(r[:, 1:] / np.where(r[:, :1] > 0, r[:, :1], np.nan))
    return *pair, pair[1] - pair[0]


def ci(d, values, weights=None):
    result = {}
    for label, group in [('pub', d.publisher), ('month', d.date), ('quarter', d.t // 3)]:
        boot = draws(d, values, group, weights)
        for name, z in zip(['early', 'recent', 'change'], boot):
            a, b = np.nanquantile(z, [.025, .975], axis=0)
            result[f'{label}_{name}_lo'] = a
            result[f'{label}_{name}_hi'] = b
    return result


def paired(d, metrics, weights=None):
    if weights is None:
        weights = np.ones(len(d))
    v = d[metrics].astype(float)
    assert v.notna().all().all()
    means = [np.average(v, axis=0, weights=weights * (d.late == s)) for s in [0, 1]]
    return pd.DataFrame(dict(metric=metrics, early=means[0], recent=means[1],
                             change=means[1]-means[0], **ci(d, v, weights)))


def blocks(d):
    assert d.complete.all()
    assert d['switch'].eq(d.way.ne('stay')).all()
    np.testing.assert_allclose(d.gain, d.m_minus_o - d.o_selection +
                               d.hist_residual + d.series_residual, atol=1e-10)
    return d


def change_rows(d):
    early, recent = [d[d.late == s] for s in [0, 1]]
    general = paired(d, LEVELS)
    general['n_early'] = len(early)
    general['n_recent'] = len(recent)
    within = d[d.into]
    if within.groupby('late').size().min() >= 15 and within.late.nunique() == 2:
        change = paired(within, ['gain', 'hist_y', 'series_y', 'member_y', 'outside_y',
                                 'series_m_p', 'hist_o_p', 'lift', 'margin', 'new_margin'])
        change.metric = 'into_' + change.metric
        change['n_early'], change['n_recent'] = within.groupby('late').size().to_list()
        general = pd.concat([general, change])
    return general


def time_summary(d):
    for label, g in [('all', d), ('early', d[d.late == 0]), ('recent', d[d.late == 1]),
                     *d.groupby('year')]:
        yield dict(period=label, blocks=len(g), firms=g.publisher.nunique(), months=g.date.nunique(),
                   rows=g.n.sum(), members=g.k.sum(), historic_hits=g.hist_y.sum(),
                   flagged_hits=g.series_y.sum(), switches=g['switch'].sum(), improvements=g.win.sum(),
                   deteriorations=g.loss.sum(), **g[LEVELS].mean().to_dict())


def switch_summary(d):
    # Partition all decisions, including those with no change.
    for when, g in [('all', d), ('early', d[d.late == 0]), ('recent', d[d.late == 1])]:
        for name, u in [('changed', g[g['switch']]), ('into', g[g.into]),
                        ('other_changes', g[g['switch'] & ~g.into]),
                        *[(group, g[g.way == group]) for group in ['stay', 'out', 'within', 'outside']]]:
            yield dict(period=when, direction=name, blocks=len(u), freq=len(u)/len(g),
                       firms=u.publisher.nunique(), win=u.win.sum(), loss=u.loss.sum(),
                       both_up=(u.hist_y.eq(1) & u.series_y.eq(1)).sum(),
                       both_down=(u.hist_y.eq(0) & u.series_y.eq(0)).sum(),
                       history_hits=u.hist_y.sum(), series_hits=u.series_y.sum(),
                       per_switch=u.gain.mean(), net=u.gain.sum(), contribution=u.gain.sum()/len(g),
                       history_mean=u.hist_y.mean(), series_mean=u.series_y.mean(),
                       uniform_member=u.member_y.mean(), uniform_outside=u.outside_y.mean(),
                       best_outside=u.hist_o_y.mean(), best_member=u.hist_m_y.mean(),
                       old_margin=u.margin.mean(), new_margin=u.new_margin.mean(),
                       lift=u.lift.mean(), market=u.market_up.mean())


def mechanism(d):
    # The sum of the contributions in each decomposition equals the period contrast exactly.
    def mean_delta(v):
        return v[d.late == 1].mean() - v[d.late == 0].mean()
    parts = dict(member_minus_outside=mean_delta(d.m_minus_o),
                 outside_ranking=-mean_delta(d.o_selection),
                 baseline_residual=mean_delta(d.hist_residual),
                 series_residual=mean_delta(d.series_residual))
    assert np.isclose(sum(parts.values()), mean_delta(d.gain))
    for name, part in parts.items():
        yield dict(method='rivals', component=name, contribution=part)
    for variable in ['switch', 'into']:
        p = d.groupby('late')[variable].mean()
        g = d[d[variable]].groupby('late').gain.mean()
        if len(g) < 2:
            continue
        rate = (p[1] - p[0])*g.mean()
        benefit = (g[1] - g[0])*p.mean()
        other = mean_delta(d.gain.where(~d[variable], 0.))
        assert np.isclose(rate + benefit + other, mean_delta(d.gain))
        for name, part in [('frequency', rate), ('net_per_switch', benefit), ('other', other)]:
            yield dict(method=variable, component=name, contribution=part)


def contributions(d):
    # Compute period-specific frequencies and conditional success jointly in every resample.
    out = []
    inc = d.gain.where(d.into, 0.)
    v = np.column_stack([d['switch'], d.into, d.gain, inc])
    for cluster, labels in [('publisher', d.publisher), ('month', d.date)]:
        old, new, _ = draws(d, v, labels)
        for name, k in [('switch', 0), ('into', 1)]:
            if d[d[name]].groupby('late').size().reindex([0, 1], fill_value=0).min() < 10:
                continue
            def split(a, b):
                ga = np.divide(a[:, k+2], a[:, k], out=np.full(len(a),np.nan), where=a[:, k]>0)
                gb = np.divide(b[:, k+2], b[:, k], out=np.full(len(b),np.nan), where=b[:, k]>0)
                f = (b[:, k] - a[:, k]) * (ga + gb) / 2
                r = (gb - ga) * (a[:, k] + b[:, k]) / 2
                return np.column_stack([f, r, b[:, 2]-a[:, 2]-f-r])
            shares = split(old, new)
            point = split(*[v[d.late == t].mean(axis=0,keepdims=True) for t in [0,1]])[0]
            lo, hi = np.nanquantile(shares,[.025,.975],axis=0)
            for metric, value, lower, upper in zip(['frequency','net_per_switch','other'],point,lo,hi):
                out.append(dict(method=name, cluster=cluster, component=metric,
                                contribution=value, lo=lower, hi=upper))
    return out


def bounds(d):
    for attr in ['lower', 'upper']:
        np.testing.assert_array_equal(d.loc[d.complete, attr], d.loc[d.complete, 'gain'])
    result = []
    for label, g in [('all', d), ('early', d[d.late == 0]), ('recent', d[d.late == 1])]:
        a = g[g.complete]
        result.append(dict(period=label, enrolled=len(g), complete=len(a), unknown=(g.upper > g.lower).sum(),
                           gain_complete=a.gain.mean(), lo=g.lower.mean(), hi=g.upper.mean()))
    a, b = result[1:]
    result.append(dict(period='change', gain_complete=b['gain_complete']-a['gain_complete'],
                       lo=b['lo']-a['hi'], hi=b['hi']-a['lo']))
    return result


def checks(d):
    # All listed exclusions are applied only to scoring.
    shared = d.groupby('publisher').late.transform('nunique').eq(2)
    selected = [
        ('all', d), ('same_firms', d[shared]), ('through_2024_06', d[d.date <= '2024-06']),
        ('skip_2020', d[d.year.ne(2020)]), ('skip_2020_21', d[~d.year.between(2020, 2021)]),
        ('skip_2020_22', d[~d.year.between(2020, 2022)]),
        ('skip_2020M03_2022M12', d[~d.date.between('2020-03', '2022-12')]),
        ('no_jun_dec', d[d.sale_month == 0]), ('only_mixed', d[d.mixed == 1]),
        ('one_member', d[d.k == 1]), ('at_least_two_members', d[d.k > 1]),
        ('no_top_five', d[~d.publisher.isin(d.publisher.value_counts().head(5).index)]),
        ('member_age24_72', d[d.member_age_log.between(np.log1p(24), np.log1p(72))]),
        ('member_age24_plus', d[d.member_age_log.ge(np.log1p(24))]),
        ('not_version', d[d.member_edition == 0]),
        ('unregistered', d[d.member_registry == 0]),
        ('registered', d[d.member_registry == 1])]
    for label, sub in selected:
        if len(sub) < 20 or sub.late.nunique() < 2:
            continue
        row = paired(sub, ['gain']).iloc[0].to_dict()
        yield dict(scope=label, early_n=(sub.late == 0).sum(), recent_n=(sub.late == 1).sum(),
                   firms=sub.publisher.nunique(), **row)


def cutoffs(d):
    # V1 singled out 2021. Show every January split with >= 2 observed years on each side.
    for year in range(int(d.year.min()) + 2, int(d.year.max())):
        data = d.assign(late=d.year.ge(year).astype(int))
        v = paired(data, ['gain']).iloc[0].to_dict()
        yield dict(year=year, n_early=(data.late==0).sum(), n_recent=(data.late==1).sum(), **v)


def leverage(d):
    for col in ['publisher', 'date', 'year']:
        for label, sub in d.groupby(col):
            v = d[d[col] != label]
            g = v.groupby('late').gain.mean()
            yield dict(unit=col, excluded=label, removed=len(sub), net_removed=sub.gain.sum(),
                       early=g[0], recent=g[1], change=g[1] - g[0])


def main(z):
    tables = dict()
    for name, g in z.groupby('sample'):
        d = blocks(g[g.complete])
        for key, func in [('periods', time_summary), ('switches', switch_summary),
                          ('mechanisms', mechanism), ('stability', checks), ('leave_one', leverage),
                          ('bounds', bounds), ('cutoffs', cutoffs), ('component_ci', contributions)]:
            rows = list(func(g if key == 'bounds' else d))
            tables.setdefault(key, []).append(pd.DataFrame(rows).assign(sample=name))
        tables.setdefault('contrasts', []).append(change_rows(d).assign(sample=name))
    for key, parts in tables.items():
        save(pd.concat(parts), key + '.csv')
