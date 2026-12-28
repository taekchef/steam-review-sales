"""Standalone independent checks on the printed exhibits. No archives needed."""
from pathlib import Path
import numpy as np
import pandas as pd


def read(name):
    return pd.read_csv(Path(__file__).resolve().parent/(name+'.csv'))


def eq(a,b):
    np.testing.assert_allclose(a,b,rtol=1e-6,atol=1e-6,equal_nan=True)


def check():
    e=read('evidence')
    assert len(e)==754 and e.launch.nunique()==178 and e.series.nunique()==84
    assert not e.duplicated(['old','launch']).any()
    assert (e.group_sub==e.substitute_native.eq(1)).all()
    assert (e.group_story==(e.plot_direct_main.eq(1)&e.substitute_native.eq(0))).all()
    assert (e.group_story&e.group_sub).sum()==0
    assert e.group_story.sum()==25 and e.group_sub.sum()==18 and e.group_theme.sum()==349
    assert e.group_close_only.sum()==236
    assert (e.old_t>=e.t).sum()==3
    assert e[e.previous_recommended==1].series.nunique()==1
    t=read('training')
    assert (t.last_target<=t.first_launch-2).all() and (t.train>=300).all()
    assert (t.last_target<=(t.year-1970)*12-2).all()
    p=read('ordinary_predictions')
    assert not p.duplicated(['metric','window','launch','old']).any()
    eq(np.log1p(p.actual)-np.log1p(p.base),p.growth)
    assert p.same_pool.notna().equals(p.observed_price.notna())
    for _,z in t[t.spec!='prior'].groupby(['year','metric','window']):
        assert len(z)==2 and len(z[['games','train','test']].drop_duplicates())==1
    for row in read('prediction_errors').itertuples():
        z=p[(p.metric==row.metric)&(p.window==row.window)]
        if row.panel=='priced':
            z=z.dropna(subset=['observed_price'])
        def mae(m):
            return ((z.growth-(0 if m=='carry' else z[m])).abs().groupby(z.launch).mean()).mean()
        assert len(z)==row.pairs and z.launch.nunique()==row.n
        eq([row.mae,row.baseline_mae,row.estimate],
           [mae(row.model),mae(row.baseline),mae(row.baseline)-mae(row.model)])
    w=read('within_launch')
    eq(w.contrast,w['first']-w.second)
    r=read('mechanisms')
    eq(r.left-r.right,r.estimate)
    cols=['metric','model','focus','comparison','measure']
    g=w.groupby(cols).contrast.agg(['size','mean'])
    for col,ref in [('size','n'),('mean','estimate')]:
        eq(g[col],r.set_index(cols).loc[g.index,ref])
    for k in ['s','a']:
        post=r.query("model=='prior' and focus=='sub' and comparison=='no_sub' and measure=='post' and metric==@k")
        assert (post.n.iloc[0],post.negative.iloc[0])==({'s':(16,14),'a':(12,10)}[k])
        var=k+'_post_prior'
        left=e[e.group_sub==1].groupby('launch')[var].mean()
        right=e[e.group_no_sub==1].groupby('launch')[var].mean()
        eq((left-right).mean(),post.estimate.iloc[0])
    for metric in ['a','s']:
        for window in ['post','follow']:
            result=r[(r.metric==metric)&(r.model=='prior')&(r.focus=='sub')&
                     (r.comparison=='no_sub')&(r.measure==window+'_less_early')].iloc[0]
            dif=e[metric+'_'+window+'_prior']-e[metric+'_early_prior']
            left=dif[e.group_sub==1].groupby(e.launch).mean()
            right=dif[e.group_no_sub==1].groupby(e.launch).mean()
            values=(left-right).dropna()
            eq(values.mean(),result.estimate)
            assert (values<0).sum()==result.negative
            if metric=='a':
                assert len(values)==12 and (values<0).all() and result.p_holm<.025
    days=read('timing')
    for _,rows in days.groupby('sample'):
        row=rows.set_index('metric')
        for col in ('actual','ordinary'):
            eq(row.loc['lead',col]*row.loc['erasure_if_lead',col]/100,row.loc['joint_erasure',col])
        eq(row.loc[['more_early_leads','different_erasure_risk'],'difference'].sum(),
           row.loc['joint_erasure','difference'])
    paths=read('path_pairs').dropna(subset=['h_lead','lead'])
    assert len(paths)==282 and paths.block.nunique()==123 and paths.publisher.nunique()==57
    row=days.query("sample=='main'").set_index('metric')
    for prefix,col in [('','actual'),('h_','ordinary')]:
        eq(paths.groupby('block')[[prefix+'lead',prefix+'erased']].mean().mean().to_numpy()*100,
           row.loc[['lead','joint_erasure'],col])
    v=read('volume_pairs')
    eq(v.early+v.rest,v.total)
    for row in read('volume').itertuples():
        z=v[v.lead==1]
        z=z[z.comparable] if row.sample=='comparable' else z
        assert (row.negative+row.retained+row.offset_near)==row.lead==len(z)
        assert (z.total.abs()<=row.tolerance*z.early).sum()==row.offset_near
    n=read('all_twins')
    assert len(n)==4332 and n.launch.nunique()==506 and (n.first_old<n.second_old).all()
    q=n[n.both17.eq(1)]
    assert len(q)==61 and q.launch.nunique()==34 and q.post_mixed.sum()==10
    u=q.drop_duplicates(['t','first_old','second_old'])
    assert len(u)==55 and u.post_mixed.sum()==8
    m=read('twin_months')
    for r0 in q.itertuples():
        x=m[(m.launch==r0.launch)&m.old.isin([r0.first_old,r0.second_old])]
        assert len(x)==34 and x.relative.nunique()==17
        for k in ('p','discount','share','ca_price','ca_discount','ca_share'):
            a=x.pivot(index='relative',columns='old',values=k)
            assert not a.isna().any().any()
            eq(a.iloc[:,0],a.iloc[:,1])
        for col,tag in [(r0.first_old,'first'),(r0.second_old,'second')]:
            y=x.loc[x.old==col].set_index('relative').s
            eq([y.loc[-4:-2].mean(),y.loc[1:3].mean()],
               [getattr(r0,tag+'_s_base'),getattr(r0,tag+'_s_post')])
    vers=read('version_pairs')
    assert len(vers)==25 and not vers.coded.any() and vers.publisher.nunique()==21
    assert (vers.a_follow_change-vers.a_follow_same_series<0).sum()==8
    z=read('neighbours')
    assert (z.age>0).all() and (z.peer_age>0).all() and (z.old!=z.peer).all()
    assert (z.focus=='sub').sum()==12
    for f in ('same_titles','adjacent','trajectories','version_results','mechanisms',
              'prediction_errors','twin_comparison'):
        df=read(f)
        assert df['p'].isna().equals(df.p_holm.isna())
        ix=df.p.notna()
        assert (df.loc[ix,'p_holm']+1e-9>=df.loc[ix,'p']).all()
        assert df.loc[ix,'p_holm'].between(0,1).all()
    print('OK | time splits, common support, MAE, within-launch contrasts, cumulative volumes, price histories, versions, multiplicity')


if __name__=='__main__':
    check()
