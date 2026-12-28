"""Distinguish early incidence from conditional reversal, including a volume audit."""
import pandas as pd
import numpy as np

from data import bootstrap, BASE, WINDOWS, save


def paths(data,df,start=-1,end=12,unit='index',add=1):
    """Return early/following excess and lead indicators for matched old/control titles."""
    w = (start,end)
    old = data.raw(df,'s',w)
    ref = data.raw(df,'s',w,'peer')
    b = data.mean(df,'s',BASE)
    c = data.mean(df,'s',BASE,'peer')
    valid = (b>0)&(c>0)&np.isfinite(old+ref).all(axis=1)
    b = np.where(b>0,b,np.nan)
    c = np.where(c>0,c,np.nan)
    if unit=='index':
        gaps = (old+add)/(b[:,None]+add) - (ref+add)/(c[:,None]+add)
    elif unit=='copies':
        # Apply the control's proportional trajectory to the old game's usual rate,
        # then convert rates back to estimated copies over observed snapshot lengths.
        expected = np.maximum(0,(ref+add)*(b[:,None]+add)/(c[:,None]+add)-add)
        days = data.raw(df,'days',w)
        gaps = (old-expected)*days/30
    else:
        raise ValueError(unit)
    early = gaps[:,:1-start].sum(axis=1)
    rest = gaps[:,1-start:].sum(axis=1)
    first = early > 1e-7
    total = early+rest
    y = pd.DataFrame(dict(lead=first, erased=first & (total<=1e-7), loss=first & (rest< -1e-7),
                          net=total>1e-7, behind=(~first) & (total<=1e-7)),index=df.index,dtype=float)
    return y.assign(early=early,rest=rest,total=total).where(pd.Series(valid,index=df.index))


def decomposition(j,now,history,spec):
    # Within each event pair a second eligible placebo receives the same mass
    # as the first. Compute conditional frequencies from joint frequencies.
    ok = now.lead.notna() & history.lead.notna()
    meta = j[ok]
    columns = ['lead','erased','loss','net']
    val = pd.concat([now.loc[ok,columns],history.loc[ok,columns].add_prefix('h_')],axis=1)
    blocks = val.groupby(meta.block).mean()
    pub = meta.groupby('block').publisher.first()
    mat = blocks.groupby(pub).sum().to_numpy()
    n = len(mat)
    size = blocks.groupby(pub).size().to_numpy()
    w = np.vstack([np.ones(n),bootstrap(n)])
    a,r,f,t,b,u,g,v = ((w@mat)/(w@size)[:,None]).T
    q = r/a
    h = u/b
    early_component = (a-b)*(q+h)/2.
    reversal_component = (q-h)*(a+b)/2.
    np.testing.assert_allclose(early_component+reversal_component,r-u)
    out = []
    for key,actual,ordinary in [('lead',a,b),('joint_erasure',r,u),('erasure_if_lead',q,h),
                                ('loss_if_lead',f/a,g/b),('net_lead',t,v),
                                ('more_early_leads',early_component,None),
                                ('different_erasure_risk',reversal_component,None)]:
        change = (actual-ordinary if ordinary is not None else actual)*100
        lo,hi = np.quantile(change[1:],[.025,.975])
        out.append(dict(sample=spec,metric=key,pairs=len(meta),blocks=len(blocks),firms=n,
                        actual=actual[0]*100 if ordinary is not None else np.nan,
                        ordinary=ordinary[0]*100 if ordinary is not None else np.nan,
                        difference=change[0],lo=lo,hi=hi))
    return pd.DataFrame(out)


def run(data):
    j = data.j
    pieces = []
    volume = []
    for label,start,end,unit,add in [('main',-1,12,'index',1), ('raw',-1,12,'index',0),
                                     ('no_pre',0,12,'index',1), ('half_year',-1,6,'index',1),
                                     ('copies',-1,12,'copies',1)]:
        now = paths(data,j,start,end,unit,add)
        ordinary = []
        for lag in [24,36]:
            h = j.assign(t=j.t-lag)
            valid = all_clear(data,h,end)
            ordinary.append(paths(data,h,start,end,unit,add).where(valid))
        prior = pd.concat(ordinary).groupby(level=0).mean()
        pieces.append(decomposition(j,now,prior,label))
        if label=='main':
            pieces.append(decomposition(j,now,ordinary[0],'lag24'))
            pieces.append(decomposition(j,now,ordinary[1],'lag36'))
            clean = all_clear(data,j,end,exception=True)
            pieces.append(decomposition(j,now.where(clean),prior,'isolated'))
            raw = j[['block','publisher','month','launch','old','peer']].join(now).join(prior.add_prefix('h_'))
            save('path_pairs',raw)
        if label=='copies':
            mask = (j.s_base>=100)&(j.ref_s_base>=100)&(j.s_base/j.ref_s_base).between(1/3,3)
            pieces.append(decomposition(j,now.where(mask),prior,'copies_balanced'))
            save('volume_pairs',j[['block','publisher','month','launch','old','peer',
                 'name','focal_title','peer_title','s_base','ref_s_base']].join(now).assign(comparable=mask))
            for name,ix in [('all',j.old.notna()),('comparable',mask)]:
                eligible = now[now.lead.notna()&ix]
                leaders = eligible[eligible.lead.eq(1)]
                for bound in [.10,.25,.50]:
                    near = abs(leaders.total)<=bound*leaders.early
                    value = leaders.total/leaders.early
                    volume.append(dict(sample=name,tolerance=bound,observed=len(eligible),lead=len(leaders),
                          median_head=leaders.early.median(),median_later=leaders.rest.median(),
                          median_final=leaders.total.median(), any_later_loss=(leaders.rest<0).sum(),
                          relative_reversal=leaders.erased.sum(),offset_near=int(near.sum()),
                          negative=int((value < -bound).sum()),retained=int((value>bound).sum())))
    result=save('timing',pd.concat(pieces,ignore_index=True))
    save('volume',pd.DataFrame(volume))
    rows = result[result['sample']=='main'].set_index('metric')
    assert rows.loc['lead','pairs']==282 and rows.loc['lead','blocks']==123
    assert abs(rows.loc['joint_erasure','difference']-10.563)<.005


def all_clear(data,df,end,exception=False):
    tags = data.raw(df,'link',(-4,end))
    if exception:
        assert tags[:,4].all()
        tags[:,4] = 0
    ok = (~tags.any(axis=1))&(~data.raw(df,'link',(-4,end),'peer').any(axis=1))
    return pd.Series(ok,index=df.index)
