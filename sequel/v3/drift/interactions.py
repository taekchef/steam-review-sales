"""Direct tests of period changes across tasks, subgroups and switch directions."""
import numpy as np
import pandas as pd

from candidates import run_choice
from compare import paired, NBOOT
from data import archived, save, PANEL, TOL


def subgroup_test(a, b, label, sample):
    """DID on overlapping block sets, carrying each cluster through all four means."""
    x = pd.concat([a.assign(cell=0), b.assign(cell=1)], ignore_index=True)
    cells = x.late + 2*x.cell
    weights = np.array([-1., 1., 1., -1.])
    n = np.bincount(cells, minlength=4)
    assert (n > 0).all()
    point = np.bincount(cells, weights=x.gain)/n
    result = dict(sample=sample, contrast=label, n_a_early=n[0], n_a_recent=n[1],
                  n_b_early=n[2], n_b_recent=n[3], a_early=point[0], a_recent=point[1],
                  b_early=point[2], b_recent=point[3], change_a=point[1]-point[0],
                  change_b=point[3]-point[2], difference=point @ weights)
    for key in ['publisher', 'date']:
        groups = pd.factorize(x[key])[0]
        count = groups.max()+1
        rng = np.random.default_rng(20261228)
        w = rng.multinomial(count, np.full(count, 1/count), size=NBOOT).astype(float)
        sums = np.zeros((count, 4))
        counts = np.zeros_like(sums)
        np.add.at(counts, (groups, cells.to_numpy()), 1)
        np.add.at(sums, (groups, cells.to_numpy()), x.gain.to_numpy())
        denom = w @ counts
        diff = ((w @ sums) / np.where(denom > 0, denom, np.nan)) @ weights
        result[key + '_lo'], result[key + '_hi'] = np.nanquantile(diff, [.025, .975])
    return result


def score_models(u, tag):
    rows = []
    g = u.groupby('block')
    assert not u.y.isna().any()
    b = g.agg(publisher=('publisher', 'first'), date=('date', 'first'), t=('t', 'first'))
    b['late'] = b.date.ge('2021-01').astype(int)
    results = {}
    for algo in ['blend', 'tree', 'logit', 'rank']:
        for feature, ref in [('family', 'history'), ('full', 'lags')]:
            cols = [algo + '_' + k for k in (feature, ref)]
            vals = u[cols]
            best = vals.ge(vals.groupby(u.block).transform('max') - TOL)
            pick = best.div(best.groupby(u.block).transform('sum'), axis=0)
            y = pick.mul(u.y, axis=0).groupby(u.block).sum()
            level = (y[cols[0]] - y[cols[1]]).rename('top')
            z = b.join(level)
            fields = ['top']
            if algo != 'rank':
                score = vals.sub(u.y, axis=0).pow(2).groupby(u.block).mean()
                z['brier'] = score[cols[1]] - score[cols[0]]
                fields.append('brier')
            rows.append(paired(z, fields).assign(sample=tag, algo=algo, augmented=feature,
                                               reference=ref, blocks=len(z)))
            results[algo + '_' + feature] = z
    return pd.concat(rows), results


def calibration(z):
    x = z[z.into].copy()
    # Probabilities for the two candidates under the same augmented model.
    # Under a refit, the highest nonmember score may now belong to another title.
    # The fixed original rival's probability is merged separately.
    x['decision_gap'] = x.series_p - x.old_under_series
    x['surprise'] = x.gain - x.decision_gap
    groups = [('all', x), ('single_member', x[x.k == 1]), ('multi_member', x[x.k > 1])]
    has = x.series_cut.notna() & x.hist_cut.notna()
    for name, rule in [('unobserved', ~has), ('covered', has),
                       ('neither_cut',has & x.series_cut.eq(0) & x.hist_cut.eq(0)),
                       ('both_cut',has & x.series_cut.eq(1) & x.hist_cut.eq(1)),
                       ('member_only', has & x.series_cut.gt(x.hist_cut)),
                       ('rival_only', has & x.series_cut.lt(x.hist_cut))]:
        groups.append((name, x[rule]))
    for scope, s in groups:
        for late, g in s.groupby('late'):
            yield dict(scope=scope, late=late, n=len(g), firms=g.publisher.nunique(),
                       win=g.win.sum(), loss=g.loss.sum(), net=g.gain.sum(),
                       h_actual=g.hist_y.mean(), f_actual=g.series_y.mean(), gain=g.gain.mean(),
                       h_prob=g.hist_p.mean(), h_under_series=g.old_under_series.mean(),
                       f_prob=g.series_p.mean(), gap=g.decision_gap.mean(), surprise=g.surprise.mean(),
                       mean_member=g.member_y.mean(), market=g.market_up.mean(),
                       new_rival_differs=(g.hist_old != g.series_o_old).sum())


def main(source, z):
    results, estimates, switches = [], [], []
    for key, u in source.items():
        d = z[z.complete & z['sample'].eq(key)].copy()
        fixed = u.set_index(['block', 'old']).blend_family
        d['old_under_series'] = fixed.reindex(pd.MultiIndex.from_arrays(
            [d.block,d.hist_old])).to_numpy()
        assert d.old_under_series.notna().all()
        switches.extend(dict(sample=key, **rec) for rec in calibration(d))
        if key.startswith('legacy'):
            continue
        r = u[u.block.isin(d.block)]
        scores, _ = score_models(r, key)
        estimates.append(scores)
        results.append(subgroup_test(d[d.k > 1],d[d.k == 1],'multi_vs_one_member',key))
        if key in ['both_a','activity']:
            x = d[d.into]
            results.append(subgroup_test(x[x.k > 1],x[x.k == 1],'into_multi_vs_one',key))
            x = x.copy()
            x['gain'] -= x.series_p - x.old_under_series
            # Compare the observed period change with the gap forecast by the augmented model.
            effect = paired(x, ['gain']).assign(sample=key, algo='blend', augmented='switch_surprise',
                                               reference='implied_gap', blocks=len(x))
            estimates.append(effect)
        if key == 'activity':
            games = archived('data/games_all.csv.gz').set_index('id')
            labels = r.old.map(games.genres)
            is_action = labels.fillna('').str.split('|', regex=False).map(lambda x: 'Action' in x)
            action = run_choice(r[is_action])
            other = run_choice(r[~is_action & labels.notna()])
            results.append(subgroup_test(action, other, 'action_vs_known_nonaction', key))
            common = set(z.loc[z.complete & z['sample'].eq('both_a'),'block'])
            cut = d[d.date.le('2024-06')]
            results.append(subgroup_test(cut[cut.block.isin(common)], cut[~cut.block.isin(common)],
                                         'dual_vs_other_through_202406',key))
    # Require both actuals observed for every candidate, then take the difference of within-block gains.
    full = pd.read_csv(PANEL / 'pred_both.csv.gz')
    paired_changes = []
    for horizon in ['open', 'post']:
        tasks = ['a_' + horizon, 's_' + horizon]
        p = full[full.task.isin(tasks)]
        p = p[p.groupby('block').y.transform('count').eq(p.groupby('block').y.transform('size'))]
        stuff = {}
        for t in tasks:
            _, stuff[t] = score_models(p[p.task == t], 'common_' + t)
        for model, a in stuff[tasks[0]].items():
            s = stuff[tasks[1]][model]
            assert s.index.equals(a.index)
            merged = a.copy()
            fields = []
            for metric in (['top'] if 'brier' not in a else ['top', 'brier']):
                for label, series in [('a', a[metric]), ('s', s[metric]), ('a_minus_s', a[metric]-s[metric])]:
                    key = metric + '_' + label
                    merged[key] = series
                    fields.append(key)
            paired_changes.append(paired(merged, fields).assign(term=horizon, model=model, blocks=len(merged)))
    save(pd.concat(paired_changes), 'dual_drift.csv')
    save(pd.concat(estimates), 'algorithms.csv')
    save(results, 'interactions.csv')
    save(switches, 'incoming.csv')


if __name__ == '__main__':
    from data import samples, OUT
    main(samples(), pd.read_csv(OUT/'all_blocks.csv.gz'))
