"""Score yearly predictions without refitting the learner. All units are per 30 days."""
import os
for key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS']:
    os.environ[key] = '1'

import numpy as np
import pandas as pd

from panel import OUT, save

POINT = ['history', 'recent', 'seasonal', 'trailing', 'ridge', 'direct_core',
         'direct_life', 'direct_play', 'direct_price', 'direct_full', 'hier_uniform',
         'hier_history', 'hier_core', 'hier_full', 'blend', 'direct_coded', 'hier_coded',
         'local_single', 'transfer_tenth', 'transfer', 'transfer_blend', 'hier_transfer',
         'direct_us', 'direct_coverage', 'transfer_coverage', 'transfer_us', 'transfer_blend_us']
SALES = ['random', 'youngest', 'sales_rank']
GAIN = ['random', 'youngest', 'largest', 'smallest', 'gain_rank_core', 'gain_rank_full', 'gain_rank_coded']
DIAGNOSTIC = ['known_total_history', 'known_total_full', 'known_share']
TOL = 1e-7
N_REP = 4000


def score(pred):
    g = pred.launch
    base = pred.s_base
    sales = pred.s_post
    gain = sales - base
    pred = pred.copy()
    pred['largest'], pred['smallest'] = base, -base
    pred['random'] = 0.
    pred['youngest'] = -pred.age
    pred['known_total_history'] = pred.weight * pred.total
    pred['known_total_full'] = pred.share_full * pred.total
    pred['known_share'] = pred.pred_total * pred.target_share
    rows = pred.drop_duplicates('launch').set_index('launch')[
        ['pub', 'date', 'n', 'total', 'base_total', 'early']].copy()
    rows['price_complete'] = pred.quoted.groupby(g).min()
    rows['us_complete'] = pred.us_covered.groupby(g).min()
    rows['coded_complete'] = pred.coded.groupby(g).min()
    rows['registry_only'] = pred.registry.groupby(g).min()
    rows['overlap'] = pred.duplicated(['date', 'old'], keep=False).groupby(g).any()
    rows['min_age'] = pred.age.groupby(g).min()
    rows['tv_realized'] = (pred.weight - pred.target_share).abs().groupby(g).sum(min_count=1) / 2
    rows['gain_max'] = gain.groupby(g).max()
    rows['gain_min'] = gain.groupby(g).min()
    rows['sales_max'] = sales.groupby(g).max()
    sales_winner = sales.ge(sales.groupby(g).transform('max') - TOL)
    gain_winner = gain.ge(gain.groupby(g).transform('max') - TOL)
    assert gain_winner.groupby(g).sum().eq(1).all()
    rows['unique_sales'] = sales_winner.groupby(g).sum().eq(1)
    rows['leaders_differ'] = ~(sales_winner & gain_winner).groupby(g).any()
    rows['leader_lost'] = (sales_winner & gain.lt(-TOL)).groupby(g).any() & rows.unique_sales
    rows['gain_mixed'] = (rows.gain_max > TOL) & (rows.gain_min < -TOL)
    rows['any_gain'] = rows.gain_max > TOL
    for mode, actual, rank in [('sales', sales, SALES), ('gain', gain, GAIN)]:
        choices = {}
        for name in POINT + DIAGNOSTIC + rank:
            r = pred[name]
            if mode == 'gain' and name not in rank:
                r = r - base
            top = r.ge(r.groupby(g).transform('max') - TOL).astype(float)
            choices[name] = top / top.groupby(g).transform('sum')
        choices = pd.DataFrame(choices)
        best = actual.groupby(g).transform('max')
        loss = best - actual
        def expectation(y):
            return choices.mul(y, axis=0).groupby(g).sum(min_count=1)
        hit = expectation(loss <= TOL)
        regret = expectation(loss)
        if mode == 'gain':
            growth = expectation(actual > TOL)
            norm = regret.div((rows.gain_max - rows.gain_min).where(
                rows.gain_max - rows.gain_min > TOL), axis=0)
        else:
            norm = regret.div(rows.total.where(rows.total > TOL), axis=0)
        if mode == 'sales':
            hit_sales, loss_sales, norm_sales = hit, regret, norm
    units = pred[POINT + DIAGNOSTIC]
    pred_sum = units.groupby(g).transform('sum', min_count=1)
    share = units.div(pred_sum.where(pred_sum > 0))
    # A group forecast of zero carries no ranking signal. Use equal shares only for TV.
    share = share.mask(pred_sum.eq(0), 1. / pred.n, axis=0)
    for name in ['hier_uniform', 'hier_history', 'hier_core', 'hier_full', 'hier_coded']:
        col = name.replace('hier_', 'share_')
        share[name] = pred[col] if col in pred else (pred.weight if name == 'hier_history' else 1 / pred.n)
    metrics = dict(
        total_mae=units.groupby(g).sum(min_count=1).sub(rows.total, axis=0).abs(),
        item_mae=units.sub(sales, axis=0).abs().groupby(g).mean(),
        log_mae=np.log1p(units).sub(np.log1p(sales), axis=0).abs().groupby(g).mean(),
        tv=share.sub(pred.target_share, axis=0).abs().groupby(g).sum(min_count=1) / 2.,
        sales_hit=hit_sales, sales_loss=loss_sales, sales_loss_frac=norm_sales,
        gain_hit=hit, gain_loss=regret, gain_loss_frac=norm, selected_up=growth)
    # Verify the within-title decomposition rather than treating a falling share as falling units.
    change = (pred.total - pred.base_total) * pred.weight
    allocation = sales - pred.total * pred.weight
    np.testing.assert_allclose(gain, change + allocation, rtol=1e-7, atol=1e-4)
    np.testing.assert_allclose(allocation.groupby(g).sum(), 0, atol=1e-4)
    return rows, metrics


def feasible(w, base, actual):
    """Could a true gain leader strictly lead under these shares and any total >= 0?"""
    # Candidate i can win iff there exists Q>=0 with Q(w_i-w_j) >= b_i-b_j+tol for all j != i.
    for i in np.flatnonzero(actual >= actual.max() - TOL):
        slope, rhs = w[i] - w, base[i] - base + TOL
        rhs[i] = 0.
        if (rhs[np.abs(slope) <= 1e-14] > 0).any():
            continue
        pos, neg = slope > 1e-14, slope < -1e-14
        lo = np.max(rhs[pos] / slope[pos], initial=0.)
        hi = np.min(rhs[neg] / slope[neg], initial=np.inf)
        if lo <= hi:
            return True
    return False


def ranges(d):
    yield 'all', d
    yield 'before_2021', d[d.date < '2021-01']
    yield 'from_2021', d[d.date >= '2021-01']
    yield 'n_ge_3', d[d.n >= 3]
    yield 'n_eq_2', d[d.n == 2]
    yield 'no_repeated_old_month', d[~d.overlap]
    yield 'below_100k', d[d.base_total < 100000]
    yield 'no_top5_by_events', d[~d.pub.isin(d.pub.value_counts().head(5).index)]
    yield 'no_activision', d[d.pub != 'activision']
    yield 'only_known_pub', d[d.pub != 'unknown']
    yield 'registry_only', d[d.registry_only == 1]
    yield 'coded_complete', d[d.coded_complete == 1]
    yield 'price_complete', d[d.price_complete == 1]
    yield 'us_complete', d[d.us_complete == 1]
    yield 'us_incomplete', d[d.us_complete == 0]
    yield 'no_early_and_age5', d[(d.early == 0) & (d.min_age >= 5)]
    yield 'positive_total', d[d.total > TOL]
    for year, sub in d.groupby(d.date.str[:4]):
        yield year, sub


def summary(rows, metrics):
    scores, diagnostic = [], []
    for group, r in ranges(rows):
        m = {k: v.loc[r.index].mean() for k, v in metrics.items()}
        table = pd.DataFrame(m).rename_axis('model').reset_index()
        table.insert(0, 'group', group)
        for key, value in [('events', len(r)), ('pairs', r.n.sum()), ('pub_clusters', r.pub.nunique()),
                           ('positive_total', (r.total > TOL).sum())]:
            table[key] = value
        table['quantity_events'] = np.where(table.model.eq('known_share'), (r.total > TOL).sum(), len(r))
        scores.append(table)
        diagnostic.append(dict(
            group=group, events=len(r), pairs=r.n.sum(), zero_total=(r.total <= TOL).sum(),
            grows=r.any_gain.sum(), mixed=r.gain_mixed.sum(),
            unique_sales=r.unique_sales.sum(), sales_leader_falls=r.leader_lost.sum(),
            distinct_leaders=(r.leaders_differ & r.unique_sales).sum(),
            distinct_if_growth=(r.leaders_differ & r.any_gain).sum(),
            historical_tv=r.tv_realized.mean(), historical_tv_median=r.tv_realized.median(),
            gain_feasible=r.feasible_full.sum(), gain_feasible_history=r.feasible_history.sum(),
            total_grows=(r.total > r.base_total + TOL).sum(),
            unique_old_month=(~r.overlap).sum(), n3=(r.n >= 3).sum()))
    return pd.concat(scores), pd.DataFrame(diagnostic)


def intervals(rows, metrics):
    # Paired cluster resampling, never reassign an event to a different model.
    results = []
    contrasts = [
        ('blend', 'history'), ('blend', 'trailing'), ('blend', 'direct_full'),
        ('direct_core', 'history'), ('direct_full', 'history'), ('direct_full', 'trailing'),
        ('direct_life', 'direct_core'), ('direct_play', 'direct_life'),
        ('direct_price', 'direct_play'), ('direct_full', 'direct_price'),
        ('direct_full', 'direct_core'), ('direct_coded', 'direct_full'),
        ('hier_history', 'history'), ('hier_full', 'history'), ('hier_full', 'hier_history'),
        ('hier_full', 'direct_full'), ('hier_full', 'hier_core'), ('hier_coded', 'hier_full'),
        ('gain_rank_full', 'largest'), ('gain_rank_full', 'smallest'), ('gain_rank_full', 'random'),
        ('gain_rank_full', 'trailing'), ('gain_rank_full', 'blend'), ('gain_rank_full', 'gain_rank_core'),
        ('gain_rank_coded', 'gain_rank_full'), ('sales_rank', 'history'), ('sales_rank', 'blend'),
        ('known_total_full', 'hier_full'), ('known_total_history', 'hier_history')]
    contrasts.extend([
        ('transfer', 'history'), ('transfer', 'trailing'), ('transfer', 'local_single'),
        ('transfer', 'transfer_tenth'), ('transfer', 'blend'), ('transfer', 'direct_full'),
        ('transfer_blend', 'history'), ('transfer_blend', 'trailing'), ('transfer_blend', 'blend'),
        ('transfer_blend', 'transfer'), ('hier_transfer', 'hier_full'), ('hier_transfer', 'transfer'),
        ('hier_transfer', 'hier_history'), ('gain_rank_full', 'transfer'),
        ('direct_us', 'direct_play'), ('direct_us', 'direct_price'),
        ('direct_us', 'direct_coverage'), ('direct_coverage', 'direct_play'),
        ('transfer_us', 'transfer'), ('transfer_us', 'transfer_coverage'),
        ('transfer_coverage', 'transfer'), ('transfer_blend_us', 'transfer_blend'),
        ('transfer_blend_us', 'trailing'), ('transfer_us', 'trailing')])
    diff = pd.DataFrame({(i, j, k): v[i] - v[j] for i, j in contrasts
                         for k, v in metrics.items() if i in v and j in v})
    for group, r in ranges(rows):
        if group not in ['all', 'before_2021', 'from_2021', 'no_repeated_old_month',
                         'below_100k', 'n_ge_3', 'price_complete', 'coded_complete', 'us_complete', 'us_incomplete']:
            continue
        d = diff.loc[r.index]
        for by in (['pub', 'date'] if group in ['all', 'from_2021'] else ['pub']):
            z = d.groupby(r[by])
            sums, counts = z.sum().to_numpy(), z.count().to_numpy()
            n = len(sums)
            rng = np.random.default_rng(111)
            weights = rng.multinomial(n, np.ones(n)/n, size=N_REP).astype(float)
            draws = (weights @ sums) / (weights @ counts)
            lo, hi = np.quantile(draws, [.025, .975], axis=0)
            dmean, dn = d.mean().to_numpy(), d.count().to_numpy()
            for (model, ref, metric), a, b, c, size in zip(d.columns, dmean, lo, hi, dn):
                results.append(dict(group=group, cluster=by, model=model, reference=ref, metric=metric,
                                    events=size, clusters=n, delta=a, lo=b, hi=c))
    return pd.DataFrame(results)


def main():
    p = pd.read_csv(OUT / 'predictions.csv')
    p["weight"] = p.s_base / p.s_base.groupby(p.launch).transform("sum")
    r, m = score(p)
    for name, col in [('history', 'weight'), ('full', 'share_full')]:
        r['feasible_' + name] = pd.Series({
            k: feasible(g[col].to_numpy(), g.s_base.to_numpy(), (g.s_post-g.s_base).to_numpy())
            for k, g in p.groupby('launch')})
    scores, diagnostics = summary(r, m)
    ci = intervals(r, m)
    # One row per event for the principal comparisons. Predictions recover every other model.
    primary = ['history', 'trailing', 'direct_full', 'hier_full', 'blend', 'gain_rank_full',
               'transfer', 'transfer_blend']
    columns = {name + '_' + k: v[name] for k, v in m.items() for name in primary if name in v}
    r = r.join(pd.DataFrame(columns))
    r['correct_gain_positive'] = r.transfer_blend_gain_hit * r.any_gain
    save(r.reset_index(), 'events')
    save(scores, 'scores')
    save(diagnostics, 'diagnostics')
    save(ci, 'intervals')
    print(diagnostics.head(5).to_string(index=False))
    print(scores[scores.group == 'all'].round(4).to_string(index=False))


if __name__ == '__main__':
    main()
