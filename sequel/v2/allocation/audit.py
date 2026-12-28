"""Independent checks of units, temporal cuts, label construction and choice metrics."""
import numpy as np
import pandas as pd

from panel import OUT, load
from score import feasible
from turnover import tv


def main():
    p = pd.read_csv(OUT / 'predictions.csv')
    m = pd.read_csv(OUT / 'scores.csv')
    audit = pd.read_csv(OUT / 'folds.csv')
    x = pd.read_csv(OUT / 'transfer_folds.csv')
    assert len(audit) == 40 and len(p) == audit.test_items.sum() == 1619
    assert p.launch.nunique() == audit.test_events.sum() == 446
    assert not p.duplicated(['launch', 'old']).any()
    assert p.pub.nunique() == 164 and p.pub.eq('unknown').sum() == 7
    for d, column in [(audit, 'train_last_end'), (x, 'latest_label')]:
        cutoff = (d.test_year - 1).astype(str) + '-11'
        assert d[column].le(cutoff).all() and not d.filter(regex='^overlap_').any().any()
    # Check monthly records independently of the event summaries supplied upstream.
    raw = load('data/steam_all.csv.gz').set_index(['id', 't']).units30
    t = (p.date.str[:4].astype(int) - 1970) * 12 + p.date.str[-2:].astype(int) - 1
    for label, relative in [('s_base', [-4, -3, -2]), ('s_post', [1, 2, 3])]:
        windows = np.column_stack([
            raw.reindex(pd.MultiIndex.from_arrays([p.old, t + h])).to_numpy() for h in relative])
        np.testing.assert_allclose(windows.mean(axis=1), p[label], rtol=1e-8)
    for k in ['hier_uniform', 'hier_history', 'hier_core', 'hier_full', 'hier_coded', 'hier_transfer']:
        np.testing.assert_allclose(p[k].groupby(p.launch).transform('sum'), p.pred_total, rtol=1e-8)
    np.testing.assert_allclose(p.blend, (p.trailing + p.direct_full + p.hier_full) / 3, rtol=1e-8)
    np.testing.assert_allclose(p.transfer_blend, (p.blend + p.transfer) / 2, rtol=1e-8)
    for model in ['blend', 'transfer_blend', 'transfer_us']:
        expected = m[m.group.eq('all') & m.model.eq(model)].iloc[0]
        absolute = (p[model] - p.s_post).abs() / p.n
        np.testing.assert_allclose(absolute.sum() / 446, expected.item_mae)
        for shift, key in [(0, 'sales_hit'), (p.s_base, 'gain_hit')]:
            pred, truth = p[model] - shift, p.s_post - shift
            best = pred.groupby(p.launch).transform('max')
            assert ((best - pred).abs() < 1e-7).sum() == 446
            realized = truth.loc[pred.groupby(p.launch).idxmax()].to_numpy()
            success = np.isclose(realized, truth.groupby(p.launch).max(), atol=1e-7, rtol=0)
            np.testing.assert_allclose(success.mean(), expected[key])
    # With unchanged shares, no total can make the middle volume the unique gain leader.
    assert not feasible(np.array([.2, .3, .5]), np.array([2., 3., 5.]), np.array([0., 1., 0.]))
    assert feasible(np.array([.2, .5, .3]), np.array([2., 3., 5.]), np.array([0., 1., 0.]))
    g = pd.Series([0, 0, 1, 1])
    v = tv(pd.Series([1., 1., 1., 1.]), pd.Series([3., 1., 0., 0.]), g)
    assert v[0] == .25 and np.isnan(v[1])
    print('Allocation checks passed: raw labels, rolling folds, shares, unit MAE and top choices.')


if __name__ == '__main__':
    main()
