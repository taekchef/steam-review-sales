"""Descriptive breakdown of selection drift. No future covariates enter a prediction."""
import numpy as np
import pandas as pd

from panel import OUT, save


def main():
    r = pd.read_csv(OUT / 'events.csv').set_index('launch')
    p = pd.read_csv(OUT / 'predictions.csv')
    r['max_weight'] = p.groupby('launch').weight.max()
    r['era'] = np.where(r.date < '2021-01', 'early', 'late')
    r['size'] = r.n.clip(upper=4).astype(str)
    r['dominant'] = np.where(r.max_weight >= .8, 'high', 'low')
    r['age'] = np.where(r.min_age <= 12, 'young', 'mature')
    r['sign'] = np.where(r.total > r.base_total, 'up', 'flat_or_down')
    r['outcome'] = np.select([r.gain_mixed, r.any_gain], ['mixed', 'only_up'], default='no_growth')
    # Variables with sign and outcome are explicitly ex-post explanations.
    components, cells = [], []
    for name, by in [('count', ['size']), ('concentration', ['size', 'dominant']),
                     ('age', ['size', 'age']), ('ex_post_total', ['size', 'sign']),
                     ('ex_post_mix', ['size', 'outcome'])]:
        label = r[by].agg('+'.join, axis=1)
        rates = r.groupby([label, r.era])
        n = rates.size().unstack()
        assert n.gt(0).all().all()
        weight = n / n.sum()
        for model in ['trailing', 'direct_full', 'hier_full', 'gain_rank_full', 'blend', 'transfer',
                      'transfer_blend']:
            hit = model + '_gain_hit'
            mean = rates[hit].mean().unstack()
            for s in weight.index:
                cells.append(dict(model=model, stratification=name, cell=s, n_before=n.early[s],
                                  n_after=n.late[s], hit_before=mean.early[s], hit_after=mean.late[s]))
            shift = (weight.late - weight.early) @ mean.mean(axis=1)
            within = (mean.late - mean.early) @ weight.mean(axis=1)
            raw = r.groupby('era')[hit].mean()
            gap = raw.late - raw.early
            np.testing.assert_allclose(gap, shift + within, atol=1e-8)
            components.append(dict(model=model, stratification=name, early=raw.early, late=raw.late,
                                   raw_gap=gap, composition=shift, within=within))
    save(pd.DataFrame(components), 'periods')
    save(pd.DataFrame(cells), 'period_cells')


if __name__ == '__main__':
    main()
