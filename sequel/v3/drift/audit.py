"""Cross-check the frozen V1 and V2 reports and the exact identities used by V3."""
import numpy as np
import pandas as pd
from data import OUT, PANEL


def read(name):
    return pd.read_csv(OUT / name)


def main():
    b = read('all_blocks.csv.gz')
    scores = pd.read_csv(PANEL/'scores.csv')
    q = read('periods.csv')
    for panel, sample, task in [('activity', 'activity', 'a_open'), ('sales', 'sales', 's_open'),
                                ('both', 'both_a', 'a_open'), ('both', 'both_s', 's_open')]:
        r = scores[(scores['sample']==panel) & scores.task.eq(task)]
        for era in ['all', 'early', 'recent']:
            results = r[r.scope.eq(era)].set_index('model')
            y = q[q['sample'].eq(sample) & q.period.eq(era)].iloc[0]
            old, new = results.loc['blend_history'], results.loc['blend_family']
            assert (y.blocks, y.rows, y.historic_hits, y.flagged_hits) == (
                old.complete, old.n, old.hits, new.hits)
            np.testing.assert_allclose(y.brier_gain, old.brier - new.brier, atol=2e-9)
    previous = pd.read_csv(PANEL/'legacy_choices.csv')
    for m in ['a','s']:
        r = b[b['sample'].eq('legacy_'+m)].set_index('block').sort_index()
        v = previous[previous.task.eq(m+'_open')].set_index('block').sort_index()
        assert r.index.equals(v.index)
        np.testing.assert_array_equal(r.hist_old, v.plain_old)
        np.testing.assert_array_equal(r.series_old, v.blend_old)
        np.testing.assert_array_equal(r.gain, v['diff'])
    group = b.groupby('sample')
    counts = dict(activity=(886,771), both_a=(304,281), both_s=(304,304), sales=(743,742),
                  legacy_a=(295,295), legacy_s=(295,295))
    for key, x in group:
        assert (len(x), x.complete.sum()) == counts[key]
        d = x[x.complete]
        assert (d.gain == d.win - d.loss).all()
        assert d.loc[~d['switch'],'gain'].eq(0).all()
        assert x.loc[~x['switch'],['lower','upper']].eq(0).all().all()
        assert d.hist_y.equals(d.hist_m_y.where(d.hist_fam.eq(1), d.hist_o_y))
        assert d.series_y.equals(d.series_m_y.where(d.series_fam.eq(1), d.series_o_y))
        values = d.groupby('late').gain.mean()
        sums = read('mechanisms.csv')
        s = sums[sums['sample'].eq(key)].groupby('method').contribution.sum()
        np.testing.assert_allclose(s, values[1]-values[0], atol=1e-9)
    ages = read('ages.csv')
    joint = ages[(ages['sample']=='both_a') & (ages.period=='all')]
    assert joint.share_action.eq(1).all() and joint.entries.sum() == 4472
    flow = read('archive_flow.csv')
    assert flow.groupby('measure')['first'].sum().to_dict() == dict(a=6729,s=14797)
    both = read('dual_drift.csv')
    old = pd.read_csv(PANEL/'paired.csv')
    for term in ['open', 'post']:
        check = old[(old.term==term)&old.model.eq('blend_family') & old.metric.eq('top1')].set_index('scope')
        d = both[(both.term==term)&both.model.eq('blend_family')&both.metric.eq('top_a_minus_s')].iloc[0]
        np.testing.assert_allclose([d.early, d.recent], check.loc[['early','recent'],'contrast'],atol=1e-8)
    print('Drift checks passed: frozen archived decisions, V2 scores, samples, paired contrasts and decompositions.')


if __name__ == '__main__':
    main()
