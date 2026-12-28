"""Fixed-score candidate restrictions. These analyses do not retrain a model."""
import numpy as np
import pandas as pd

from compare import paired
from data import TOL, archived, save


def run_choice(frame):
    d = frame[frame.groupby('block').fam.transform('nunique') == 2]
    assert d.y.notna().all()
    g = d.groupby('block')
    result = g.agg(publisher=('publisher', 'first'), date=('date', 'first'), t=('t', 'first'),
                   n=('fam', 'size'), k=('fam', 'sum'))
    result['late'] = result.date.ge('2021-01').astype(int)
    for model in ['history', 'family']:
        col = 'blend_' + model
        top = d[d[col] >= g[col].transform('max') - TOL]
        assert not top.block.duplicated().any()
        result[model] = top.set_index('block').y
    result['gain'] = result.family - result.history
    return result


def summary(sample, name, b):
    e, r = b[b.late == 0], b[b.late == 1]
    result = dict(sample=sample, step=name, early_n=len(e), recent_n=len(r), pubs=b.publisher.nunique(),
                  early_rows=e.n.sum(), recent_rows=r.n.sum(), early_hist=e.history.mean(),
                  recent_hist=r.history.mean(), early_family=e.family.mean(), recent_family=r.family.mean())
    if min(len(e), len(r)) >= 10:
        result.update(paired(b, ['gain']).iloc[0].to_dict())
    else:
        result.update(early=e.gain.mean(), recent=r.gain.mean(), change=r.gain.mean()-e.gain.mean())
    return result


def candidates(d, g, first):
    u = d.copy()
    u['year'] = u.date.str[:4].astype(int)
    u['late'] = u.year.ge(2021).astype(int)
    u['age'] = u.t - u.old.map(g.t)
    u['first'] = u.old.map(first)
    u['genre_known'] = u.old.map(g.genres).notna()
    u['action'] = u.old.map(g.genres).fillna('').str.split('|', regex=False).map(lambda x: 'Action' in x)
    assert u['first'].notna().all() and u.age.gt(0).all()
    return u


def cohort_summary(u, sample):
    for window, z in [('all', u), ('early', u[u.late == 0]), ('recent', u[u.late == 1]),
                      *u.groupby('year')]:
        for is_member, group in z.groupby('fam'):
            first_seen = (group['first'] // 12) + 1970
            yield dict(sample=sample, period=window, member=is_member, blocks=group.block.nunique(),
                       entries=len(group), titles=group.old.nunique(),
                       below_24=group.age.lt(24).sum(), share_below_24=group.age.lt(24).mean(),
                       mean_age=group.age.mean(), median_age=group.age.median(),
                       entrants_after_2020=first_seen.gt(2020).sum(),
                       first_seen_median=first_seen.median(),
                       median_base=group.base_size.median(), share_action=group.action.mean(), missing_genre=(~group.genre_known).sum())


def restrictions(u):
    # Shared roles are checked on actual complete test blocks. They are ex-post support tests.
    same_role = u.groupby(['old', 'fam']).late.transform('nunique').eq(2)
    same_title = u.groupby('old').late.transform('nunique').eq(2)
    for label, keep in [('age_24_plus', u.age.ge(24)), ('age_24_72', u.age.between(24, 72)),
                        ('age_48_plus', u.age.ge(48)), ('age_72_plus', u.age.ge(72)),
                        ('younger_than_24', u.age.lt(24)), ('seen_by_2017', u['first'] < 12*(2018-1970)),
                        ('same_titles', same_title), ('same_role', same_role), ('action', u.action),
                        ('not_action', ~u.action & u.genre_known), ('not_action_incl_unknown', ~u.action)]:
        z = u[keep]
        if z.block.nunique() and (z.groupby('block').fam.nunique() == 2).any():
            yield label, run_choice(z)


def cross_panel(broad, narrow, label):
    # Keep both the original broad scores and original dual-panel scores. No common fit is assumed.
    common = set(broad.block) & set(narrow.block)
    wide = broad[broad.block.isin(common)]
    linked = narrow[narrow.block.isin(common)]
    keys = ['block', 'old', 'publisher', 'launch', 'fam', 'y']
    limited = wide.merge(linked[keys], on=keys, how='inner', validate='one_to_one')
    assert len(limited) == len(linked)
    restricted = run_choice(limited)
    shared = run_choice(wide)
    dual = run_choice(linked)
    assert restricted.index.equals(dual.index) and shared.index.equals(dual.index)
    priority = [
        ('01_wide', run_choice(broad)),
        ('02_wide_through_2024_06', run_choice(broad[broad.date < '2024-07'])),
        ('03_common_blocks_wide_candidates', shared),
        ('04_common_blocks_joint_candidates', restricted),
        ('05_joint_scores_common_blocks', dual),
        ('06_joint_all', run_choice(narrow))]
    chain = []
    prev = None
    for step, d in priority:
        row = summary(label, step, d)
        if prev is not None:
            row['contribution'] = row['change'] - prev['change']
        prev = row
        chain.append(row)
    assert np.isclose(sum(x['contribution'] for x in chain[1:]), chain[-1]['change']-chain[0]['change'])
    p = shared[['publisher', 'date', 't', 'late']].copy()
    p['choice_set'] = restricted.gain - shared.gain
    p['scores'] = dual.gain - restricted.gain
    p['combined'] = dual.gain - shared.gain
    differences = paired(p, ['choice_set', 'scores', 'combined']).assign(sample=label)
    return chain, differences


def main(raw, z):
    games = archived('data/games_all.csv.gz').set_index('id')
    firsts, annual, ages, tests = {}, [], [], []
    for m, key in [('a', 'activity_all'), ('s', 'steam_all')]:
        x = archived('data/' + key + '.csv.gz')
        first = x.groupby('id').t.min()
        last = x.groupby('id').t.max()
        for year, r in x.groupby(1970 + x.t // 12):
            annual.append(dict(measure=m, year=year, entries=len(r), titles=r.id.nunique(),
                               first=(1970+first//12).eq(year).sum(), final=(1970+last//12).eq(year).sum()))
        firsts[m] = first
    clean, bridge, deltas = {}, [], []
    for name in ['activity', 'both_a', 'both_s', 'sales']:
        d = raw[name]
        take = z.loc[(z['sample'] == name) & z.complete, 'block']
        u = candidates(d[d.block.isin(take)], games, firsts[d.task.iat[0][0]])
        clean[name] = u
        ages.extend(cohort_summary(u, name))
        tests.extend([summary(name, label, b) for label, b in restrictions(u)])
        # The evaluation rule is identical to that of the main replay.
        b = run_choice(u)
        np.testing.assert_allclose(b.gain, z.loc[(z['sample'] == name) & z.complete].set_index(
            'block').loc[b.index, 'gain'])
    for name, joint in [('activity', 'both_a'), ('sales', 'both_s')]:
        logs, diffs = cross_panel(clean[name], clean[joint], name)
        bridge.extend(logs)
        deltas.append(diffs)
    save(annual, 'archive_flow.csv')
    save(ages, 'ages.csv')
    save(tests, 'restricted.csv')
    save(bridge, 'bridge.csv')
    save(pd.concat(deltas), 'bridge_contrasts.csv')


if __name__ == '__main__':
    from data import samples, OUT
    main(samples(), pd.read_csv(OUT / 'all_blocks.csv.gz'))
