"""Explanatory panel regressions. No contemporaneous variable enters any forecast."""
import numpy as np
import pandas as pd
from scipy.stats import t as student_t


def center(z, group, weights):
    n = group.max()+1
    totals = np.zeros((n,z.shape[1]))
    np.add.at(totals, group, z*weights[:,None])
    return totals/np.bincount(group,weights=weights)[:,None]


def residualize(values, groups, weights, tol=1e-10):
    """Alternating weighted projections remove arbitrary title and calendar means."""
    z = np.asarray(values,float).copy()
    for _ in range(1000):
        for g in groups:
            z -= center(z,g,weights)[g]
        if np.abs(center(z,groups[0],weights)).max() < tol:
            assert np.abs(center(z,groups[1],weights)).max() < tol
            return z
    raise RuntimeError('Fixed effects did not converge')


def prune(d):
    """Retain common title and date support. Iterate when dropping a month removes
    the only event of a game or vice versa."""
    d = d.copy()
    while len(d):
        n = len(d)
        for key in ['old','t']:
            d = d[d.groupby(key).event.transform('nunique').eq(2)]
        if n == len(d):
            return d
    raise ValueError('No overlap')


def estimate(d, terms, targets, contrasts, weight):
    old, month, pub = [pd.factorize(d[k])[0] for k in ['old','t','old_pub']]
    assert np.min([min(old),min(month),min(pub)]) >= 0
    # A title gets half its weight on event months and half on ordinary months.
    w = (1./d.groupby(['old','event']).t.transform('size').to_numpy()
         if weight=='title' else np.ones(len(d)))
    z = residualize(d[terms+targets],[old,month],w)
    x = z[:,:len(terms)] * np.sqrt(w)[:,None]
    y = z[:,len(terms):] * np.sqrt(w)[:,None]
    assert np.linalg.matrix_rank(x)==x.shape[1]
    beta = np.linalg.solve(x.T@x,x.T@y)
    err = y-x@beta
    assert np.abs(x.T@err).max() < 1e-6
    # At least one constant is redundant across the two sets of fixed effects.
    k = len(terms)+len(np.unique(old))+len(np.unique(month))-1
    result = []
    for label, coeffs in contrasts.items():
        contrast = np.array([coeffs.get(name,0.) for name in terms])
        point = contrast @ beta
        scores = err * (x @ np.linalg.solve(x.T@x,contrast))[:,None]
        output = pd.DataFrame({'metric':targets,'contrast':label,'coefficient':point})
        for name, groups in [('pub',pub), ('month',month)]:
            nc = groups.max()+1
            a = np.zeros((nc,len(targets)))
            np.add.at(a,groups,scores)
            se = np.sqrt((a*a).sum(axis=0)*nc/(nc-1)*(len(x)-1)/(len(x)-k))
            r = student_t.ppf(.975,nc-1)*se
            output['lo_'+name] = point-r
            output['hi_'+name] = point+r
            output['p_'+name] = 2*student_t.sf(abs(point)/se,nc-1)
        output['p'] = output[['p_pub','p_month']].max(axis=1)
        result.append(output)
    return pd.concat(result).assign(rows=len(d),events=int(d.event.sum()),titles=old.max()+1,
                                    months=month.max()+1,publishers=pub.max()+1,weight=weight)


def design(panel,n,base,periods,price_groups,outcomes):
    month_range = np.arange(n.t.min(),n.t.max()+1)
    d = pd.MultiIndex.from_product([n.old.unique(),month_range],names=['old','t']).to_frame(index=False)
    d['old_pub'] = d.old.map(n.set_index('old').old_pub.groupby(level=0).first())
    release = n.t-n.age
    d['age'] = d.t-d.old.map(release.groupby(n.old).first())
    d['event'] = pd.MultiIndex.from_frame(d[['old','t']]).isin(
        pd.MultiIndex.from_frame(n[['old','t']])).astype(int)
    assert d.event.sum()==len(n.drop_duplicates(['old','t']))
    d = d.loc[d.age>=5].copy()
    known = panel.series(d,'link',(-4,3))
    assert known[d.event.to_numpy()==1,4].all()
    d['isolated'] = known.sum(axis=1)==d.event
    d = d.loc[d.isolated | d.event.eq(1)].copy()
    score = outcomes(panel,d,periods={k:periods[k] for k in ['pre','open','post']})
    valid = score.notna().all(axis=1)
    d = d[valid].copy()
    targets = [k+'__'+metric for k in ['pre','open','post'] for metric in ['active','sales','wedge']]
    d = d.join(score.loc[:,targets])
    d['band'] = price_groups(panel,d)
    d['cut'] = (d.band=='cut').astype(int)
    d['rise'] = (d.band=='rise').astype(int)
    d['xcut'] = d.event*d.cut
    d['xrise'] = d.event*d.rise
    if 'cut' in panel.data:
        d['deeper10'] = (panel.mean(d,'cut',(0,0))-panel.mean(d,'cut',base))/10.
        d['more_days10'] = 3*(panel.mean(d,'share',(0,0))-panel.mean(d,'share',base))
        d['xdeeper10'] = d.event*d.deeper10
        d['xmore_days10'] = d.event*d.more_days10
    d['log_age'] = np.log1p(d.age)
    for k in ['a','s']:
        d['level_'+k] = np.log1p(panel.mean(d,k,base))
        d['slope_'+k] = np.log1p(panel.mean(d,k,(-2,-2))) - np.log1p(panel.mean(d,k,(-4,-4)))
    assert not d[['old_pub','event','age']+targets].isna().any().any()
    return d,targets


def run(panel,n,base,periods,price_groups,outcomes,store,prefix=''):
    d,targets = design(panel,n,base,periods,price_groups,outcomes)
    history = ['log_age','level_a','level_s','slope_a','slope_s']
    parts = []
    for sample, sub in [('all',d), ('priced',d[d.band!='missing']),
                        ('isolated_priced',d[d.isolated & d.band.ne('missing')])]:
        if prefix and sample=='all':
            continue
        data = prune(sub)
        specs = ['FE','history','price','interaction']
        if prefix:
            specs += ['deeper10','more_days10']
        for spec in specs:
            if sample=='all' and spec in ['price','interaction']:
                continue
            terms = ['event']
            contrasts = {'launch':{'event':1}}
            if spec!='FE':
                terms += history
            if spec in ['deeper10','more_days10']:
                terms += [spec, 'x'+spec]
                contrasts = {'launch_constant_discount':{'event':1},
                             'ordinary_slope':{spec:1},'extra_slope':{'x'+spec:1},
                             'launch_slope':{spec:1,'x'+spec:1}}
            if spec in ['price','interaction']:
                terms += ['cut','rise']
                contrasts.update(cut={'cut':1},rise={'rise':1})
            if spec=='interaction':
                terms += ['xcut','xrise']
                contrasts = {
                    'launch_stable':{'event':1},
                    'launch_cut':{'event':1,'xcut':1},
                    'launch_rise':{'event':1,'xrise':1},
                    'extra_cut':{'xcut':1},
                    'extra_rise':{'xrise':1},
                    'cut_ordinary':{'cut':1},
                    'cut_launch':{'cut':1,'xcut':1},
                    'rise_ordinary':{'rise':1},
                    'rise_launch':{'rise':1,'xrise':1},
                }
            for weight in ['title','equal_rows']:
                r = estimate(data,terms,targets,contrasts,weight)
                r[['window','metric']] = r.metric.str.split('__',expand=True)
                parts.append(r.assign(sample=sample,spec=spec))
    store(prefix+'fixed_effects',parts,['sample','spec','weight'])
    if prefix:
        profiles(d,panel,targets,store)


def profiles(d,panel,targets,store):
    data = d[d.band!='missing'].copy()
    data['age_lt24'] = data.age.lt(24).astype(float)
    data['age_ge60'] = data.age.ge(60).astype(float)
    data['past_vs_recent'] = np.log1p(panel.mean(data,'s',(-16,-5)))-data.level_s
    data['past_ccu'] = np.log1p(panel.mean(data,'a',(-16,-5)))
    results = []
    for name, fields in [('age',['age_lt24','age_ge60']), ('history',['past_vs_recent','past_ccu'])]:
        sample = prune(data.dropna(subset=fields))
        terms = ['event','log_age','level_a','level_s','slope_a','slope_s','cut','rise']
        contrasts = {}
        for col in fields:
            cross = 'event_'+col
            sample[cross] = sample.event*sample[col]
            contrasts[col] = {cross:1}
            terms += [col,cross]
        if name=='age':
            contrasts['launch_24_59'] = {'event':1}
            contrasts['launch_under24'] = {'event':1,'event_age_lt24':1}
            contrasts['launch_over59'] = {'event':1,'event_age_ge60':1}
        for weight in ['title','equal_rows']:
            z = estimate(sample,terms,targets,contrasts,weight)
            z[['window','metric']] = z.metric.str.split('__',expand=True)
            results.append(z.assign(spec=name))
    store('us_profiles',results,['spec','weight'])
