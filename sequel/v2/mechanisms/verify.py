"""After run.py, check identities, published values and a separate dummy-variable FE fit."""
from run import HERE, pd, np
from fixed_effects import estimate


def table(name):
    return pd.read_csv(HERE/(name+'.csv'))


def close(actual,want,tol=1e-5):
    np.testing.assert_allclose(actual,want,atol=tol,rtol=1e-7)


def fixed_effects_test():
    # Unbalanced toy panel with both unit and time shifters. Explicit dummy fit
    # checks the result of the alternating demeaning algorithm for both weights.
    g = np.random.default_rng(111)
    d = pd.MultiIndex.from_product([range(9),range(11)],names=['old','t']).to_frame(index=False)
    d = d[(d.old + d.t)%5!=1].copy()
    d['event'] = ((3*d.old+d.t)%4==0).astype(int)
    d['old_pub'] = d.old//2
    d['x'] = g.normal(size=len(d))
    d['y'] = 5*d.event - 2*d.x + np.sin(d.old) + d.t**2 + g.normal(size=len(d))
    for mode in ('title','equal_rows'):
        got = estimate(d,['event','x'],['y'],{'mark':{'event':1}, 'sum':{'event':1,'x':1}}, mode)
        w = (1./d.groupby(['old','event']).t.transform('size').to_numpy()
             if mode=='title' else np.ones(len(d)))
        z = np.c_[d.event,d.x,pd.get_dummies(d.old),pd.get_dummies(d.t,drop_first=True)]
        beta = np.linalg.lstsq(z*np.sqrt(w[:,None]), d.y*np.sqrt(w), rcond=None)[0]
        close(got.coefficient,[beta[0],beta[:2].sum()],tol=1e-8)


def tables_test():
    for name in ['dynamics','us_matched','price_calendar','us_price_calendar',
                 'price_contrast','us_price_contrast','placebo','hours','content','lifecycle','us_content']:
        r = table(name)
        close(r.left-r.right,r.gap)
        assert (r.clusters<=r.units).all() and (r.units<=r.rows).all()
        assert (r.p_holm.dropna()+1e-8>=r.p.dropna()).all()
    raw = table('us_content').query('match=="raw"')
    legacy = table('content').query('sample=="available"')
    chk = raw.merge(legacy,on=['window','feature','metric'],validate='1:1')
    assert len(chk)==len(raw)
    for name in ('left','right','gap','negative','units'):
        close(chk[name+'_x'],chk[name+'_y'])
    dyn = table('dynamics')
    for col in ['left','right','gap']:
        w = dyn.pivot(index=['sample','window'],columns='metric',values=col)
        close(w.active,w.both+w.active_only)
        close(w.sales,w.both+w.sales_only)
        close(w.wedge,w.active-w.sales)
        close(w.both+w.active_only+w.sales_only+w.neither,0 if col=='gap' else 100)
    all0 = dyn.query('sample=="all" and window=="open"').set_index('metric')
    close(all0.loc[['active','sales','wedge'],'gap'],[22.31,2.39,19.91],.005)
    counts = table('us_cells').set_index('sample').rows
    assert counts.both_known==664 and counts.stable_stable==258
    assert counts.old_cut_only+counts.peer_cut_only+counts.neither_cut+counts.cut_cut==counts.both_known
    assert counts.both_known+counts.incomplete==959
    paths = table('trajectories')
    for column in ['left','cases']:
        w = paths.pivot(index=['sample','window'],columns='metric',values=column)
        close(w.lead,w.lead_erased+w.lead_shrinks+w.lead_extends)
        close(w.net_lead,w.lead_shrinks+w.lead_extends+w.late_recovery)
        close(w.lead+w.late_recovery+w.persistent_lag,
              100 if column=='left' else paths.set_index(['sample','window']).groupby(level=[0,1]).rows.max())
    for file in ['fixed_effects','us_fixed_effects','us_profiles']:
        d = table(file)
        keys = [v for v in ['sample','spec','contrast','window','weight'] if v in d]
        w = d.pivot(index=keys,columns='metric',values='coefficient')
        close(w.wedge,w.active-w.sales)
    s = table('us_fixed_effects').query(
        'sample=="priced" and spec=="price" and contrast=="launch" and weight=="title" and window=="open"'
    ).set_index('metric')
    assert (s.rows==32761).all() and (s.titles==464).all() and (s.events==1021).all()
    close(s.loc[['active','sales','wedge'],'coefficient'],[22.53,5.18,17.35],.005)
    print('OK. Matched contrasts, trajectories, price coverage and weighted fixed effects verified.')


if __name__ == '__main__':
    fixed_effects_test()
    tables_test()
