"""Yearly rolling tests of direct, hierarchical and ranking predictions."""
import os
for key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS']:
    os.environ[key] = '1'

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

from panel import cohort, features, folds, save
from transfer import external


def scaled(x, xx, w):
    s = StandardScaler().fit(x, sample_weight=w)
    return s.transform(x).clip(-4, 4), s.transform(xx).clip(-4, 4)


def forecast(x, xx, old, new, prior, w, linear=False):
    y = np.log1p(new) - np.log1p(old)
    if linear:
        x, xx = scaled(x, xx, w)
        model = Ridge(alpha=40)
    else:
        model = HistGradientBoostingRegressor(
            max_iter=65, learning_rate=.06, max_leaf_nodes=6, min_samples_leaf=12,
            l2_regularization=5, random_state=11, early_stopping=False)
    model.fit(x, y, sample_weight=w)
    return np.expm1(np.log1p(prior) + model.predict(xx).clip(-3, 3)).clip(min=0)


def softmax(scores, groups):
    maximum = np.full(groups.max() + 1, -np.inf)
    np.maximum.at(maximum, groups, scores)
    e = np.exp(scores - maximum[groups])
    return e / np.bincount(groups, weights=e)[groups]


def learn_share(tr, te, x, xx):
    # Grouped cross entropy with log(base share) offset and a ridge penalty.
    x, xx = scaled(x, xx, 1 / tr.n.to_numpy())
    ok = tr.total.to_numpy() > 0
    x = x[ok]
    target = tr.target_share.to_numpy()[ok]
    offset = np.log(tr.weight.to_numpy()[ok])
    groups = pd.factorize(tr.launch[ok])[0]
    assert len(groups)
    def objective(b):
        p = softmax(offset + x @ b, groups)
        loss = -target @ np.log(p) + 10 * (b @ b)
        grad = x.T @ (p - target) + 20 * b
        return loss, grad
    result = minimize(objective, np.zeros(x.shape[1]), jac=True, method='L-BFGS-B')
    if not result.success:
        raise RuntimeError(result.message)
    pred = softmax(np.log(te.weight.to_numpy()) + xx @ result.x, pd.factorize(te.launch)[0])
    np.testing.assert_allclose(pd.Series(pred).groupby(te.launch.to_numpy()).sum(), 1.0)
    return pred


def ranker(tr, te, x, xx, gain):
    # Bidirectional comparisons, equal launch weights, tied targets contribute no loss.
    if gain:
        x = np.column_stack([x, x * tr.weight.to_numpy()[:, None]])
        xx = np.column_stack([xx, xx * te.weight.to_numpy()[:, None]])
    x, xx = scaled(x, xx, 1 / tr.n.to_numpy())
    y = tr.s_post.to_numpy() - (tr.s_base.to_numpy() if gain else 0.)
    pairs, weights = [], []
    for idx in tr.groupby('launch').indices.values():
        a, b = np.triu_indices(len(idx), 1)
        i, j = idx[a], idx[b]
        delta = y[i] - y[j]
        use = np.abs(delta) > 1e-7
        if not use.any():
            continue
        diff = (x[i] - x[j])[use] * np.sign(delta[use, None])
        pairs.append(diff)
        weights.extend([.5 / use.sum()] * use.sum())
    p = np.concatenate(pairs)
    model = LogisticRegression(C=.1, fit_intercept=False, max_iter=500)
    model.fit(np.vstack([p, -p]), np.repeat([1, 0], len(p)),
              sample_weight=np.tile(weights, 2))
    assert model.n_iter_[0] < 500
    return model.decision_function(xx)


def predict(u, m, f, totals, proxies, cols):
    outside, individual, price_history = external(u, m, forecast)
    output, logs = [], []
    for tr, te, log in folds(u, m):
        row = te[['date', 'pub', 'split', 'launch', 'old', 'n', 'age', 'registry', 'early',
                  's_base', 's_post', 'base_total', 'total', 'weight', 'target_share']].copy()
        row['coded'] = f.loc[te.index, 'known_play_close']
        row['quoted'] = f.loc[te.index, 'has_price']
        row['history'] = te.s_base
        row[['recent', 'trailing', 'seasonal']] = proxies.loc[te.index]
        w = 1. / tr.n.to_numpy()
        w /= w.mean()
        for name, keys in cols.items():
            x, xx = f.loc[tr.index, keys].to_numpy(), f.loc[te.index, keys].to_numpy()
            args = x, xx, tr.s_base.to_numpy(), tr.s_post.to_numpy(), te.s_base.to_numpy(), w
            row['direct_' + name] = forecast(*args)
            if name == 'full':
                row['ridge'] = forecast(*args, linear=True)
                row['sales_rank'] = ranker(tr, te, x, xx, False)
            if name in ['core', 'full', 'coded']:
                row['share_' + name] = learn_share(tr, te, x, xx)
                row['gain_rank_' + name] = ranker(tr, te, x, xx, True)
        a = tr.drop_duplicates('launch').set_index('launch')
        b = te.drop_duplicates('launch').set_index('launch')
        pred = forecast(totals.loc[a.index].to_numpy(), totals.loc[b.index].to_numpy(),
                        a.base_total.to_numpy(), a.total.to_numpy(), b.base_total.to_numpy(),
                        np.ones(len(a)))
        row['pred_total'] = te.launch.map(pd.Series(pred, index=b.index))
        row['hier_history'] = row.pred_total * row.weight
        row['hier_uniform'] = row.pred_total / row.n
        for name in ['core', 'full', 'coded']:
            row['hier_' + name] = row.pred_total * row['share_' + name]
        row['blend'] = (row.direct_full + row.hier_full + row.trailing) / 3.
        row['local_single'] = forecast(
            individual.loc[tr.index].to_numpy(), individual.loc[te.index].to_numpy(),
            tr.s_base.to_numpy(), tr.s_post.to_numpy(), te.s_base.to_numpy(), w)
        quote = f[cols['play']].join(price_history)
        row['us_covered'] = quote.loc[te.index, 'us_covered']
        only_coverage = cols['play'] + ['us_covered', 'us_count', 'us_season_known']
        for name, keys in [('direct_coverage', only_coverage), ('direct_us', list(quote))]:
            row[name] = forecast(
                quote.loc[tr.index, keys].to_numpy(), quote.loc[te.index, keys].to_numpy(),
                tr.s_base.to_numpy(), tr.s_post.to_numpy(), te.s_base.to_numpy(), w)
        row[outside.columns] = outside.loc[te.index]
        row['transfer_blend'] = (row.transfer + row.blend) / 2
        row['transfer_blend_us'] = (row.transfer_us + row.blend) / 2
        shared = row.transfer / row.transfer.groupby(row.launch).transform('sum')
        row['hier_transfer'] = row.pred_total * shared.fillna(row.weight)
        output.append(row)
        logs.append(log)
    pred = pd.concat(output).sort_index()
    assert len(pred) == 1619 and pred.launch.nunique() == 446
    assert pred.index.equals(u.index[u.year >= 2017])
    assert pred.drop(columns='target_share').notna().all().all()
    return pred, pd.DataFrame(logs)


def main():
    u, m = cohort()
    pred, audit = predict(u, m, *features(u, m))
    save(audit, 'folds')
    save(pred, 'predictions')
    print(f'{len(audit)} folds, {len(pred)} held-out pairs in {pred.launch.nunique()} launches')


if __name__ == '__main__':
    main()
