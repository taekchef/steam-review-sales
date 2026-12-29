"""Audit the monthly event plot and ROC from frozen data. Optionally refit the two-game example."""
import argparse
import sys
from zipfile import ZipFile

from deck import PPTX, ROOT, chart

sys.path.insert(0, str(ROOT / 'policy'))
from data import candidate, metadata, np, pd, raw, train
from extract import ORIG
from fit import fit
from sklearn.metrics import roc_auc_score, roc_curve


def monthly_gaps():
    """Return group-weighted differences in growth rates, months -1 through +12, in pp."""
    with ZipFile(ORIG) as original:
        path, = (p for p in original.namelist() if p.endswith('/results/joint_matches.csv'))
        pairs = pd.read_csv(original.open(path))
    dates = pd.PeriodIndex(pairs.month, freq='M').asi8
    data = {}
    for field, panel in [('a', 'legacy'), ('s', 'sales')]:
        values = raw(panel).set_index(['id', 't'])['mean']
        for game, prefix in [('old', ''), ('peer', 'ref_')]:
            key = prefix + field
            data[key] = np.column_stack([
                values.reindex(pd.MultiIndex.from_arrays([pairs[game], dates + k])).to_numpy()
                for k in range(-4, 13)
            ])
            np.testing.assert_allclose(data[key][:, :3].mean(axis=1), pairs[key + '_base'], rtol=1e-7)
    curve = []
    for k in range(-1, 13):
        ok = np.logical_and.reduce([np.isfinite(v[:, 4 + k]) for v in data.values()])
        growth = {name: v[ok, 4 + k] > pairs.loc[ok, name + '_base'].to_numpy() + 1e-7
                  for name, v in data.items()}
        grouped = pd.DataFrame(growth, index=pairs.loc[ok, 'block']).groupby(level=0).mean()
        if k == 0:
            assert (ok.sum(), len(grouped)) == (959, 358)
        curve.append([100 * (grouped[m] - grouped['ref_' + m]).mean() for m in ('a', 's')])
    return np.asarray(curve).T


def monthly(z):
    np.testing.assert_allclose(monthly_gaps(), chart(z, 10)[1][1:], atol=0.000051)


def roc(z):
    scores = pd.read_csv(ROOT / 'policy/pred_refresh.csv.gz')
    scores = scores[scores.groupby('block').y.transform('count') == scores.groupby('block').y.transform('size')]
    assert (len(scores), scores.block.nunique()) == (18042, 903)
    weights = 1 / scores.groupby('block').y.transform('size')
    labels, (grid, baseline, rank, ensemble) = chart(z, 16)
    assert labels == ['随机判断', '成对排序', '等权集成']
    np.testing.assert_allclose(grid, np.linspace(0, 1, 81))
    np.testing.assert_allclose(grid, baseline)
    for model, curve, auc in [('rank_full', rank, .656), ('full', ensemble, .695)]:
        x, y, _ = roc_curve(scores.y, scores[model], sample_weight=weights)
        tpr = np.interp(grid, x, y)
        tpr[0] = 0
        np.testing.assert_allclose(tpr, curve, atol=0.00000051)
        assert round(roc_auc_score(scores.y, scores[model], sample_weight=weights), 3) == auc


def refit(z):
    # Reconstruct both candidate sets without using the training cache.
    meta = metadata()
    panels = {'a': raw('refresh'), 's': raw('sales')}
    online = candidate(panels['a'], meta, 680)
    sales = candidate(panels['s'], meta, 656).rename(columns={'a_base': 's_base', 'a_older': 's_older'})
    keys = ['block', 'old', 'launch', 't', 'fam']
    joint = online.merge(sales[keys + ['s_base', 's_older']], on=keys, validate='1:1')
    joint = joint[joint.groupby('block').fam.transform('nunique').eq(2)]
    joint = joint.sort_values(['t', 'block', 'old']).reset_index(drop=True)
    xs = train.enrich(joint, {k: v.set_index(['id', 't'])['mean'] for k, v in panels.items()}, 'both')
    for year, fold, prior, test, _ in train.groups(joint, meta):
        if (year, fold) != (2019, 2):
            continue
        tr = prior[prior.a_open.notna()]
        weights = 1 / tr.groupby('block').old.transform('size').to_numpy()
        y = (tr.a_open > tr.a_base + 1e-7).astype(float).to_numpy()
        case = test.query('publisher == "waltermachado" and date == "2019-02"').sort_values('old')
        assert case.old.tolist() == [357070, 546090]
        expected = np.asarray(chart(z, 6)[1][1:])[::-1]
        for j, name in enumerate(['history', 'family']):
            lr, tree = fit(xs[name], tr, case, y, weights / weights.mean())
            blend = (lr + tree) / 2
            np.testing.assert_allclose(blend, expected[:, j], atol=1e-7)
            if name == 'family':
                np.testing.assert_allclose(np.column_stack([lr, tree, blend]), chart(z, 8)[1][1:], atol=1e-7)
            print(name, 'logit, tree, blend', np.column_stack([lr, tree, blend]).round(6))
        return
    raise AssertionError('Missing 2019 test fold 3')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refit-example', action='store_true')
    args = parser.parse_args()
    with ZipFile(PPTX) as z:
        monthly(z)
        roc(z)
        print('Verified the 14 event months and both 81-point ROC curves.', flush=True)
        if args.refit_example:
            refit(z)
