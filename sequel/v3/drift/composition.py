"""Exploratory standardisation of early vs recent backtests, not a deployed prediction."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from compare import paired
from data import save


def common_support(d):
    return d[d.groupby('publisher').late.transform('nunique').eq(2)].copy()


def decomposition(d):
    """Separate support changes, publisher frequencies, and within-firm changes."""
    c = common_support(d)
    n = c.groupby(['publisher', 'late']).size().unstack()
    w = n / n.sum()
    for name in ['gain', 'hist_y', 'series_y', 'member_y', 'hist_o_y', 'switch', 'into']:
        rates = c.groupby(['publisher', 'late'])[name].mean().unstack()
        full = d.groupby('late')[name].mean()
        overlap = c.groupby('late')[name].mean()
        within = ((rates[1] - rates[0]) * w.mean(axis=1)).sum()
        mix = ((w[1] - w[0]) * rates.mean(axis=1)).sum()
        left = overlap[0] - full[0]
        right = full[1] - overlap[1]
        np.testing.assert_allclose(full[1]-full[0], within + mix + left + right, atol=1e-9)
        yield dict(metric=name, publishers=len(n), common_early=n[0].sum(), common_recent=n[1].sum(),
                   early=full[0], recent=full[1], change=full[1]-full[0],
                   early_support=left, recent_support=right, mix=mix, within=within,
                   falling=(rates[0] > rates[1]).sum(), rising=(rates[0] < rates[1]).sum(),
                   constant=(rates[1] == rates[0]).sum())


def weights(d, scheme):
    cohort = ['log_n', 'log_k','member_age_log', 'outside_age_log',
              'member_size_log', 'outside_size_log', 'member_slope', 'outside_slope',
              'member_vol', 'outside_vol']
    calendar = ['season_x', 'season_y', 'sale_month']
    kinds = ['member_action', 'member_adventure', 'member_simulation', 'member_strategy',
             'member_indie', 'member_rpg', 'member_numbered', 'member_edition', 'member_registry']
    all_x = cohort + calendar + kinds
    if scheme.startswith('common'):
        d = common_support(d)
    w = np.ones(len(d))
    if scheme in ('common_equal', 'common_overlap'):
        freq = d.groupby(['publisher','late']).late.transform('size')
        if scheme == 'common_equal':
            w = (1 / freq).to_numpy()
        else:
            w = 1 - (freq / d.groupby('publisher').late.transform('size')).to_numpy()
    if scheme in ('cohort', 'catalog', 'common_catalog', 'common_calendar_ex_post', 'rival_balance'):
        fields = cohort if scheme == 'cohort' else all_x.copy()
        if scheme == 'common_calendar_ex_post':
            fields += ['market_up']
        if scheme == 'rival_balance':
            fields += ['hist_m_p', 'hist_o_p', 'hist_fam']
        x = d[fields]
        if scheme.startswith('common'):
            x = x.join(pd.get_dummies(d.publisher, dtype=float))
        x = x.loc[:, x.std(ddof=0) > 1e-9]
        x = (x - x.mean()) / x.std(ddof=0)
        # Fit a period classifier on observed covariates. No performance outcome enters.
        model = LogisticRegression(C=1., max_iter=1000, tol=1e-8).fit(x, d.late)
        assert model.n_iter_[0] < 1000
        p = model.predict_proba(x)[:,1]
        w = np.where(d.late == 1, 1-p, p)
    summary = {}
    equalised = []
    for period in [0, 1]:
        use = d.late.eq(period)
        u = w[use]
        norm = u / u.sum()
        assert u.min() > 0 and np.isfinite(norm).all()
        label = 'early' if not period else 'recent'
        summary[label + '_n'] = len(u)
        summary[label + '_ess'] = 1 / (norm @ norm)
        summary[label + '_max'] = norm.max()
        equalised.append(pd.Series(norm, index=d.index[use]))
    w = pd.concat(equalised).loc[d.index]
    diagnostics = []
    for col in all_x + ['market_up']:
        v = d[col]
        e, r = [(w * v).groupby(d.late).sum()[s] for s in [0, 1]]
        scale = v.std(ddof=0)
        diagnostics.append(dict(feature=col, early=e, recent=r,
                                smd=(r-e)/scale if scale > 1e-9 else 0.))
    smd = [abs(x['smd']) for x in diagnostics if x['feature'] in all_x]
    summary.update(max_smd=max(smd), mean_smd=np.mean(smd))
    mix = w.groupby([d.publisher, d.late]).sum().unstack(fill_value=0.)
    summary['publisher_tv'] = (mix[0] - mix[1]).abs().sum() / 2
    summary['publishers'] = d.publisher.nunique()
    return d, w.to_numpy(), summary, diagnostics


def strata(d):
    groupings = {
        'candidates': pd.cut(d.n, [0,5,15,np.inf], labels=['2-5','6-15','16+']),
        'members': np.where(d.k > 1,'many','one'),
        'age_index': pd.cut(d.member_age_log, np.log1p([0,24,60,96,np.inf]),
                            labels=['up_to_24','25-60','61-96','97+']),
        'scale': pd.cut(d.member_size_log, np.log1p([0,10,100,1000,np.inf]),
                        labels=['up_to_10','10-100','100-1000','1000+']),
        'action': np.select([d.member_action.eq(1), d.member_action.eq(0)],
                            ['all','none_or_unknown'],default='part'),
        'release_type': np.select([d.member_edition.gt(0), d.member_numbered.gt(0)],
                                  ['version_or_extra','numbered'], default='other'),
        'peak': np.where(d.sale_month==1,'jun_dec','other_month'),
        'market_ex_post': pd.cut(d.market_up, [0,.33,.5,1], labels=['low','mid','high']),
        'prior_gap':pd.cut(d.margin, [-np.inf,0,.05,.15,np.inf],
                           labels=['member_leads','0-5pp','5-15pp','above_15pp'])}
    for k, grouping in groupings.items():
        for (cell, era), g in d.groupby([grouping,d.late], observed=True):
            yield dict(factor=k, category=cell, late=era, blocks=len(g), firms=g.publisher.nunique(),
                       avg_n=g.n.mean(), hist=g.hist_y.mean(), series=g.series_y.mean(), gain=g.gain.mean(),
                       switched=g['switch'].sum(), into=g.into.sum(), wins=g.win.sum(), losses=g.loss.sum(),
                       share_of_period=len(g)/d.late.eq(era).sum(), contribution=g.gain.sum()/d.late.eq(era).sum())


def main(z):
    details, results, decomp, cells = [], [], [], []
    for name in ['activity', 'both_a', 'sales', 'both_s']:
        d = z[z.complete & z['sample'].eq(name)]
        decomp.extend([dict(sample=name, **x) for x in decomposition(d)])
        cells.extend([dict(sample=name, **x) for x in strata(d)])
        for scheme in ['unweighted', 'cohort', 'catalog', 'rival_balance', 'common_raw',
                       'common_equal', 'common_overlap', 'common_catalog', 'common_calendar_ex_post']:
            r, w, summary, diagnostic = weights(d, scheme)
            details.extend([dict(sample=name, scheme=scheme, **x) for x in diagnostic])
            for col in ['hist_y','series_y','hist_o_y','member_y','into','market_up']:
                vals = (r[col] * w).groupby(r.late).sum()
                summary[col + '_early'] = vals[0]
                summary[col + '_recent'] = vals[1]
            results.append(dict(sample=name, scheme=scheme, **summary,
                                **paired(r, ['gain'], w).iloc[0].to_dict()))
    save(results, 'balanced.csv')
    save(details, 'balance_check.csv')
    save(decomp, 'decomposition.csv')
    save(cells, 'strata.csv')


if __name__ == '__main__':
    from data import OUT
    main(pd.read_csv(OUT/'all_blocks.csv.gz'))
