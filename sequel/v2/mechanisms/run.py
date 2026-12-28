"""Compare activity, estimated purchase flows, timing, prices and hand-coded mechanisms.

Runs without network access from the three restored snapshot archives. Nothing here is
a feature for the predictive models. See README.md for estimands and limitations.
"""
import os
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / 'restored'
EPS = 1e-7
SEED = 11882
NREP = 4000
WINDOWS = {'pre': (-1, -1), 'open': (0, 0), 'post': (1, 3), 'late': (4, 6),
           'year': (7, 12), 'follow': (4, 12), 'total': (-1, 12)}
BASE = (-4, -2)
PERIODS = {'trend2': ((-7, -5), (-10, -8)), 'trend1': (BASE, (-7, -5))}
PERIODS.update({k: (v, BASE) for k, v in WINDOWS.items()})


def member(z, suffix):
    keys = [s for s in z.namelist() if s.endswith(suffix)]
    if len(keys) != 1:
        raise ValueError((suffix, keys))
    return BytesIO(z.read(keys[0]))


def read(z, suffix):
    return pd.read_csv(member(z, suffix), low_memory=False,
                       compression='gzip' if suffix.endswith('.gz') else None)


def date_month(s):
    return pd.PeriodIndex(s, freq='M').asi8


class Panel:
    """Dense arrays restricted to the actual analysis IDs, no zero fill."""
    def __init__(self, ids, series, links):
        self.ids = pd.Index(np.unique(ids))
        self.data = {}
        self.origin = 470
        shape = (len(self.ids), 250)
        for key, (df, col) in series.items():
            d = df.loc[df.id.isin(self.ids)]
            assert not d.duplicated(['id', 't']).any()
            vals = np.full(shape, np.nan)
            vals[self.ids.get_indexer(d.id), d.t - self.origin] = d[col]
            assert np.nanmin(vals) >= 0
            self.data[key] = vals
        # Conservative exclusion includes grade 3 studio prefixes as well as main links.
        links = links[links.old.isin(self.ids) & links.grade.ge(3)]
        self.data['link'] = np.zeros(shape)
        self.data['link'][self.ids.get_indexer(links.old), links.t - self.origin] = 1

    def series(self, d, key, window, side='old', shift=0):
        idx = self.ids.get_indexer(d[side])
        assert np.all(idx >= 0)
        x, y = window
        t = d.t.to_numpy() + shift - self.origin
        assert t.min() + x >= 0 and t.max() + y < self.data[key].shape[1]
        return self.data[key][idx[:, None], t[:, None] + np.arange(x, y + 1)]

    def mean(self, d, key, window, side='old', shift=0):
        return self.series(d, key, window, side, shift).mean(axis=1)

    def other_link(self, d, end, shift=0):
        seen = np.zeros(len(d), dtype=bool)
        for side in ['old', 'peer']:
            a = self.series(d, 'link', (-4, end), side, shift)
            if side == 'old' and shift == 0:
                assert a[:, 4].all()
                a[:, 4] = 0
            seen |= a.any(axis=1)
        return seen


def inputs():
    with ZipFile(DATA / '第11组-多市场研究复算包.zip') as z:
        j = read(z, 'results/joint_matches.csv')
        n = read(z, 'results/named_events.csv')
        links = read(z, 'results/title_check.csv')
        games = read(z,'data/games_all.csv.gz').set_index('id')
        a = read(z, 'activity_all.csv.gz')
        s = read(z, 'steam_all.csv.gz')
    with ZipFile(DATA / '第11组-外部训练与真实销量检验.zip') as z:
        prices = read(z, 'quotes.csv.gz')
    with ZipFile(DATA / '第11组-数据和模型复算包.zip') as z:
        with ZipFile(member(z, '用途替代与销量-复算包.zip')) as sub:
            lab = read(sub, 'labels.csv.gz')
            reg = read(sub, '/registry.csv.gz').query('rel=="coded"')
            lab = lab.merge(reg[['launch', 'old', 't', 'old_t']], on=['launch', 'old'], validate='1:1')
    assert (len(j), j.block.nunique(), j.publisher.nunique(), len(lab)) == (959, 358, 95, 754)
    assert not j.duplicated(['block', 'old']).any()
    j = j.merge(links[['launch', 'old', 'age', 't']], on=['launch','old'], how='left', validate='1:1')
    j['day'] = pd.to_datetime(j.launch.map(games.date)).dt.day
    assert (j.t == date_month(j.month)).all()
    n = n[n.rel.isin(['registry', 'title_company']) &
          n.s_base.gt(0) & n.a_base.gt(0)].dropna(
              subset=['s_open', 'a_open', 's_post', 'a_post']).copy()
    n['t'] = date_month(n.date)
    n['old_pub'] = n.old.map(games.pub).str.split('|',regex=False).str[0].fillna('unknown')
    n['publisher'] = n.publisher.fillna('unknown')
    n['age'] = n.t - n.old.map(games.t)
    n['block'] = n.publisher + '~' + n.t.astype(str)
    assert (len(n), n.launch.nunique()) == (1421, 652)
    ids = np.r_[j.old, j.peer, lab.old, n.old]
    panel = Panel(ids, {'a': (a, 'mean'), 's': (s, 'units30'), 'days': (s, 'days'),
                        'p': (prices, 'usd')}, links)
    for side, prefix in [('old',''), ('peer','ref_')]:
        for key in ['a','s']:
            for label, w in {'base': BASE, 'older': (-7,-5), **WINDOWS}.items():
                if label not in ('follow', 'total'):
                    np.testing.assert_allclose(panel.mean(j, key, w, side),
                                               j[prefix + key + '_' + label],
                                               rtol=1e-7, atol=1e-7, equal_nan=True)
    return panel, j, n, lab


@lru_cache(maxsize=128)
def weights(n):
    return np.random.default_rng(SEED).multinomial(n, np.ones(n)/n, size=NREP)


def summarize(meta, left, right, unit='block', cluster='publisher'):
    """Equal weight per unit. Resample whole clusters, not rows or titles.

    left/right may have different missingness by outcome. Complete observations must
    be aligned before calling this function.
    """
    assert left.index.equals(right.index) and left.columns.equals(right.columns)
    keep = left.notna() & right.notna()
    # Use one mean per publisher-month, old title, or manually coded launch.
    group = meta[unit] if unit in meta else pd.Series(meta.index, index=meta.index)
    x = left.where(keep).groupby(group).mean()
    y = right.where(keep).groupby(group).mean()
    assert meta.groupby(group)[cluster].nunique().max() == 1
    label = meta.groupby(group)[cluster].first()
    diff = x-y
    tot = diff.groupby(label).sum()
    num = diff.groupby(label).count()
    output = []
    for col in x.columns:
        used = num[col] > 0
        a = tot.loc[used, col].to_numpy()
        b = num.loc[used, col].to_numpy()
        g = len(a)
        if not g:
            continue
        d = a.sum()/b.sum()
        lo = hi = p = np.nan
        if g >= 5:
            w = weights(g)
            lo, hi = np.quantile((w @ a) / (w @ b), (.025, .975))
            se = np.sqrt(g/(g-1) * np.square(a-b*d).sum()) / b.sum()
            if se > 1e-12:
                p = 2*student_t.sf(abs(d)/se, g-1)
        output.append(dict(metric=col, rows=int(keep[col].sum()), units=int(b.sum()),
                           clusters=g, left=x[col].mean(), right=y[col].mean(), gap=d,
                           lo=lo, hi=hi, p=p))
    return pd.DataFrame(output)


def store(name, parts, family=None):
    tab = pd.concat(parts, ignore_index=True)
    if family is not None:
        # Within each documented exploratory family apply Holm's step-down adjustment.
        tab['p_holm'] = np.nan
        for _, group in tab.groupby(family):
            p = group.p.dropna().sort_values()
            tab.loc[p.index, 'p_holm'] = np.minimum(1, (p*np.arange(len(p), 0, -1)).cummax())
    tab.to_csv(HERE/(name+'.csv'), encoding='utf-8-sig', float_format='%.9g', index=False)
    return tab


def outcomes(panel, j, side='old', shift=0, periods=PERIODS):
    out = {}
    for key, (window, base) in periods.items():
        a = panel.mean(j,'a',window,side,shift)
        s = panel.mean(j,'s',window,side,shift)
        a0 = panel.mean(j,'a',base,side,shift)
        s0 = panel.mean(j,'s',base,side,shift)
        ok = (a0>0) & (s0>0) & np.isfinite(a+s)
        da = a-a0 > EPS
        ds = s-s0 > EPS
        stats = {'active': da, 'sales': ds, 'wedge': da.astype(int)-ds.astype(int),
                 'both': da & ds, 'active_only': da & ~ds,
                 'sales_only': ~da & ds, 'neither': ~da & ~ds,
                 'log_a': np.log1p(a)-np.log1p(a0), 'log_s': np.log1p(s)-np.log1p(s0)}
        for col, values in stats.items():
            out[key+'__'+col] = np.where(ok, values * (1 if col.startswith('log') else 100), np.nan)
    return pd.DataFrame(out, index=j.index)


def split_metric(tab):
    tab[['window', 'metric']] = tab.metric.str.split('__', expand=True)
    return tab


def price_groups(panel, d, side='old'):
    ratio = panel.mean(d,'p',(0,0),side)/panel.mean(d,'p',BASE,side)
    return np.select([ratio < .9, ratio <= 1.1, ratio > 1.1], ['cut','stable','rise'], default='missing')


def dynamics(panel, j):
    both = [outcomes(panel, j, side) for side in ['old', 'peer']]
    valid = pd.concat(both, axis=1).notna().all(axis=1)
    price = price_groups(panel,j)
    ref_price = price_groups(panel,j,'peer')
    clean3 = ~panel.other_link(j,3)
    clean12 = ~panel.other_link(j,12)
    ok12 = both[0].total__active.notna() & both[1].total__active.notna()
    age = j.age
    scopes = {'all': j.t.notna(), 'balanced': valid, 'clean3': clean3, 'clean12': clean12 & ok12,
              'clean_balanced': valid & clean12, 'registry': j.rel.eq('registry'), 'recent': j.t.ge(612),
              'age_lt24': age.lt(24), 'age_24_59': age.between(24,59), 'age_ge60': age.ge(60),
              'day01_10': j.day.le(10), 'day11_20': j.day.between(11,20), 'day21_end': j.day.gt(20),
              'age_5_23': age.between(5,23), 'one_launch': j.single.eq(1), 'close': j.distance.lt(1.3),
              'stable_both': (price=='stable') & (ref_price=='stable'),
              'priced_both': (price!='missing') & (ref_price!='missing'),
              **{'price_'+k: price==k for k in ('cut','stable','rise','missing')}}
    results = []
    for name, ix in scopes.items():
        r = split_metric(summarize(j[ix], both[0].loc[ix], both[1].loc[ix]))
        results.append(r.assign(sample=name))
    tab = store('dynamics', results, ['sample'])
    core = tab[(tab.window=='open') & (tab['sample']=='all')].set_index('metric')
    assert np.allclose(core.loc[['active','sales'],'gap'], [22.31,2.39], atol=.005)
    assert np.isclose(core.loc['active','gap'],core.loc['both','gap']+core.loc['active_only','gap'])
    assert np.isclose(core.loc['sales','gap'],core.loc['both','gap']+core.loc['sales_only','gap'])
    return scopes


def hours(panel,j):
    """Scenario only. If every estimated purchase generated h hours of playing in a
    30-day month, how often would the CCU increment still exceed that allowance?"""
    results = []
    for sample, ref, mask in [
        ('all', BASE, j.t.notna()), ('vs_pre', (-1,-1), j.t.notna()),
        ('regular', BASE, (j.s_base>=100)&(j.a_base>=10)&(j.ref_s_base>=100)&(j.ref_a_base>=10)),
        ('positive_sales',BASE, j.s_open.gt(0)&j.ref_s_open.gt(0))]:
        for multiplier in (1,2):
            sides = []
            for side in ['old','peer']:
                change = panel.mean(j,'a',(0,0),side)-panel.mean(j,'a',ref,side)
                sold = multiplier*panel.mean(j,'s',(0,0),side)
                sides.append(pd.DataFrame({str(h): (720*change > h*sold + EPS)*100.
                                           for h in (15,30,60,120,240,720)}))
            r = summarize(j[mask], sides[0][mask], sides[1][mask])
            for k,x in zip(('old_cases', 'peer_cases'), sides):
                r[k] = r.metric.map((x[mask]/100).sum().astype(int))
            results.append(r.assign(sample=sample, sales_multiplier=multiplier))
    store('hours', results, ['sample'])


def paths(panel,j,shift=0):
    """Classify *relative* trajectories with fixed title and matched control.
    Normalized cumulative units per 30 days. Scale each by its own baseline.
    """
    out = {}
    for label, early, finish, addon in [('main',-1,12,1), ('raw',-1,12,0), ('open',0,12,1),
                                         ('near',-1,6,1), ('short',-1,3,1)]:
        values = []
        for side in ['old','peer']:
            base = panel.mean(j,'s',BASE,side,shift)
            x = panel.series(j,'s',(early,finish),side,shift)
            denom = np.where(base > 0,base+addon,np.nan)
            values.append((x+addon)/denom[:,None])
        valid = np.isfinite(values[0]+values[1]).all(axis=1)
        diff = values[0]-values[1]
        early_delta = diff[:, :1-early].mean(axis=1)
        late_delta = diff[:, 1-early:].mean(axis=1)
        total_delta = diff.mean(axis=1)
        early_win = (early_delta>EPS)
        late_win = (late_delta>EPS)
        net_win = (total_delta>EPS)
        # With equal baselines throughout an early lead cannot be erased if the late
        # relative change is also positive.
        assert not (valid & early_win & late_win & ~net_win).any()
        cats = {'lead': early_win, 'lead_extends': early_win & late_win,
                'lead_shrinks': early_win & ~late_win & net_win,
                'lead_erased': early_win & ~net_win,
                'late_recovery': ~early_win & net_win,
                'persistent_lag': ~early_win & ~net_win, 'net_lead': net_win,
                'ties_early': abs(early_delta)<=EPS, 'ties_net': abs(total_delta)<=EPS}
        for k,v in cats.items():
            out[label+'__'+k] = np.where(valid,100.*v,np.nan)
        # Compare cumulative change magnitude as well as the sign.
        if addon:
            out[label+'__log_ratio'] = np.where(valid,np.log(values[0].mean(axis=1))-
                                                  np.log(values[1].mean(axis=1)),np.nan)
    return pd.DataFrame(out,index=j.index)


def placebo(panel,j,scopes):
    results = []
    y = paths(panel,j)
    for scope in ['all','clean12','registry','recent','age_lt24','age_24_59','age_ge60',
                  'price_cut','price_stable','price_rise','price_missing']:
        mask = ~panel.other_link(j,12) if scope == 'clean12' else scopes[scope]
        r = split_metric(summarize(j[mask], y[mask], 0*y[mask]))
        r['cases'] = [int(round(y.loc[mask, w+'__'+k].sum()/100))
                      if k!='log_ratio' else np.nan for w,k in zip(r.window,r.metric)]
        results.append(r.assign(sample=scope))
    # The comparison against zero is just a level. Drop meaningless p-values.
    store('trajectories',[r.drop(columns=['right','p','gap']) for r in results])
    short = {k:PERIODS[k] for k in ['pre','open','post']}
    def compare(shift):
        a = outcomes(panel,j,'old',shift,short)
        b = outcomes(panel,j,'peer',shift,short)
        diff = a-b
        diff['change__wedge'] = diff.open__wedge - diff.pre__wedge
        diff['change__sales'] = diff.post__sales - diff.pre__sales
        return diff
    # Align paired event-time gaps to ordinary windows of the exact same pair.
    tests = []
    for horizon, event, shifts, fn in [
            (3,compare(0),(-12,-24),compare),
            (12,y.filter(regex='^main__'),(-24,-36),lambda dt: paths(panel,j,dt).filter(regex='^main__'))]:
        prior = []
        for dt in shifts:
            p = fn(dt)
            # Require both titles to be free of other known links throughout the
            # baseline-to-end interval. Also require complete outcomes throughout.
            ok = ~panel.other_link(j,horizon,dt) & p.notna().all(axis=1)
            prior.append(p.where(ok))
        historical = pd.concat(prior).groupby(level=0).mean()
        for mode, earlier in [('avg',historical),('first',prior[0])]:
            for sample, mask in [('all', j.t.notna()), ('clean',~panel.other_link(j,horizon))]:
                ok = mask & earlier.notna().all(axis=1) & event.notna().all(axis=1)
                r = split_metric(summarize(j[ok], event[ok], earlier[ok]))
                tests.append(r.assign(sample=sample, horizon=horizon, history=mode))
    store('placebo', tests, ['horizon','history','sample'])


def within(meta, scores, treatment, unit, cluster):
    """Compare characteristics only when observed on both sides in the same unit."""
    indicator = pd.Series(treatment,index=meta.index)
    agg = scores.groupby([meta[unit], indicator]).mean()
    if not {0.,1.} <= set(agg.index.get_level_values(1)):
        return pd.DataFrame()
    x = agg.xs(1.,level=1)
    y = agg.xs(0.,level=1)
    idx = x.index.intersection(y.index)
    if not len(idx):
        return pd.DataFrame()
    assert meta.groupby(unit)[cluster].nunique().max() == 1
    labels = meta.groupby(unit)[cluster].first().loc[idx].to_frame()
    labels['index_id'] = idx
    result = summarize(labels,x.loc[idx],y.loc[idx],unit='index_id',cluster=cluster)
    if result.empty:
        return result
    result['positive'] = result.metric.map((x.loc[idx]-y.loc[idx] > EPS).sum())
    result['negative'] = result.metric.map((x.loc[idx]-y.loc[idx] < -EPS).sum())
    count = scores.groupby([meta[unit],indicator]).count()
    a = count.xs(1.,level=1).loc[idx]
    b = count.xs(0.,level=1).loc[idx]
    result['rows'] = result.metric.map((a+b).where((a>0)&(b>0)).sum().astype(int))
    return split_metric(result)


def prices(panel,n,prefix=''):
    # Same-title comparisons. Collapse overlapping releases to one title-month.
    # The grouping label for repeated titles is the OLD game's first publisher.
    base = n.drop_duplicates(['old','t']).copy()
    old = base[['old','t','old_pub']].reset_index(drop=True)
    periods = {k:PERIODS[k] for k in ['pre','open','post']}
    scores = outcomes(panel,old,periods=periods)
    assert scores.notna().all().all()
    parts = []
    for df,unit,cluster in [(old,'old','old_pub'),(n,'launch','publisher')]:
        score = outcomes(panel,df,periods=periods)
        for limit in (.1,.2):
            change = panel.mean(df, 'p',(0,0))/panel.mean(df, 'p',BASE)
            # Keep stable reference band fixed. No .8-.9 ratio in the stricter test.
            contrast = np.select([change<1-limit, (change>=.9)&(change<=1.1)], [1.,0.],np.nan)
            r = within(df,score,contrast,unit,cluster)
            parts.append(r.assign(unit=unit,cut=limit))
    store(prefix+'price_contrast',parts,['unit','cut'])

    # Same title, same calendar month, same direction of observed US price change
    # in an earlier period with no known link in the entire [-4,3] window.
    old['band'] = price_groups(panel,old)
    old['ratio'] = panel.mean(old,'p',(0,0))/panel.mean(old,'p',BASE)
    old['month'] = old.t % 12
    h = pd.MultiIndex.from_product([old.old.unique(),np.arange(544,654)],
                                    names=['old','t']).to_frame(index=False)
    h = h.loc[(panel.series(h,'link',(-4,3))==0).all(axis=1)].copy()
    h['band'] = price_groups(panel,h)
    h['ratio'] = panel.mean(h,'p',(0,0))/panel.mean(h,'p',BASE)
    h['month'] = h.t % 12
    hscore = outcomes(panel,h,periods=periods)
    valid = hscore.notna().all(axis=1) & h.band.ne('missing')
    cols = ['old','month','band']
    pool = old.rename_axis('row').reset_index().merge(
        h.loc[valid].rename_axis('ref').reset_index(),on=cols,suffixes=['','_ref'])
    pool = pool[pool.t_ref<pool.t].copy()
    assert (pool.t-pool.t_ref).min()>=12 and (pool.band!='missing').all()
    pool['distance'] = (pool.ratio-pool.ratio_ref).abs()
    parts = []
    for method, pick in [
            ('calendar_band',pool), ('distance05',pool[pool.distance<=.05]),
            ('latest',pool.sort_values('t_ref').drop_duplicates('row',keep='last'))]:
        ref = hscore.loc[pick.ref].groupby(pick.row.to_numpy()).mean()
        rows = old.loc[ref.index]
        for band in ('all','cut','stable','rise'):
            meta = rows if band=='all' else rows[rows.band==band]
            r = summarize(meta,scores.loc[meta.index],ref.loc[meta.index],unit='old',cluster='old_pub')
            parts.append(split_metric(r).assign(match=method, band=band,
                                                ordinary_rows=pick.row.isin(meta.index).sum()))
    store(prefix+'price_calendar',parts,['match','band'])
    return old


def mechanism_scores(panel,df):
    """Allow different sales and activity coverage. Display both full sales and
    matched-observable results so the activity coverage condition remains visible."""
    result = {}
    for metric, key in [('active','a'),('sales','s')]:
        change = {}
        for w in ('trend1','pre','open','post','follow','total'):
            win, prior = PERIODS[w]
            now = panel.mean(df,key,win)
            before = panel.mean(df,key,prior)
            ok = (before>0)&np.isfinite(now)
            change[w] = np.where(ok,np.log1p(now)-np.log1p(before),np.nan)
            result[w+'__log_'+key] = change[w]
            result[w+'__'+metric] = np.where(ok,(now-before>EPS)*100.,np.nan)
        result['net__log_'+key] = change['post'] - change['trend1']
    out = pd.DataFrame(result, index=df.index)
    for w in ['open','post','follow']:
        out[w+'__wedge'] = out[w+'__active'] - out[w+'__sales']
    return out


def content(panel,lab):
    rel = lab.relation
    close = lab.play_close.eq(2).astype(float).where(lab.play_close.notna())
    sub = lab.substitute_native
    groups = {
        'story_main': lab.plot_direct_main,
        'story_no_sub': lab.plot_direct_main.where(sub.eq(0)),
        'story_evidence': lab.direct_corroborated,
        'story_vs_world': rel.eq('D').astype(float).where(rel.isin(['D','W'])),
        'world_vs_independent': rel.eq('W').astype(float).where(rel.isin(['W','X'])),
        'shared_theme': rel.eq('W').astype(float).where(lab.plot_direct_main.notna()),
        'plot_link': lab.plot_link,
        'play_only': close.where(sub.eq(0)),
        'practice': lab.practice_bridge.where(sub.eq(0)),
        'same_mode': lab.mode_same.where(sub.eq(0)),
        'substitution': sub,
        'sub_when_close': sub.where(close.eq(1)),
        'versus': sub.where(sub.eq(0)|lab.versus_successor.eq(1)),
        'content': sub.where(sub.eq(0)|lab.direct_content.eq(1)),
    }
    scores = mechanism_scores(panel,lab)
    priced = price_groups(panel,lab)
    scores['open__price_cut'] = np.where(priced!='missing',100.*(priced=='cut'),np.nan)
    scores['base__age'] = lab.t - lab.old_t
    joint = scores[['post__active','post__sales','open__active','open__sales']].notna().all(axis=1)
    out = []
    for scope, ix in [('available',lab.t.notna()), ('joint',joint)]:
        for name, contrast in groups.items():
            r = within(lab[ix],scores[ix],contrast[ix],'launch','series')
            if not r.empty:
                out.append(r.assign(sample=scope,feature=name))
    # One exploratory family per coverage rule, across mechanisms and outcomes.
    store('content',out,['sample'])


def lifecycle(panel,j,n):
    parts = []
    for df,unit,cluster in [(n,'launch','publisher'),(j,'block','publisher')]:
        score = mechanism_scores(panel,df)
        if unit=='block':
            # Within each block compare age groups' differences from matched peers.
            ref = df.drop(columns=['old']).rename(columns={'peer':'old'})
            score = score - mechanism_scores(panel,ref)
        age = df.age
        for definition,indicator in [
            ('under24',age.lt(24).astype(float)), ('under24_min5',age.lt(24).astype(float).where(age>=5)),
            ('under24_vs60',age.lt(24).astype(float).where((age<24)|(age>=60))),
            ('atleast60',age.ge(60).astype(float))]:
            r = within(df,score,indicator,unit,cluster)
            parts.append(r.assign(unit=unit,age_comparison=definition))
    store('lifecycle',parts,['unit'])


if __name__ == '__main__':
    panel, matched, expanded, labels = inputs()
    scope = dynamics(panel, matched)
    hours(panel, matched)
    placebo(panel, matched, scope)
    prices(panel,expanded)
    content(panel,labels)
    lifecycle(panel,matched,expanded)
    from fixed_effects import run as run_fe
    run_fe(panel,expanded,BASE,PERIODS,price_groups,outcomes,store)
    from us_prices import run as run_us, content_prices
    run_us(panel,matched,expanded,HERE,BASE,PERIODS,price_groups,outcomes,
           store,summarize,split_metric,prices,run_fe)
    content_prices(panel,labels,HERE,BASE,summarize,store)
