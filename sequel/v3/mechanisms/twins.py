"""Enumerate *all* co-launched old-title pairs, including the negative cases."""
import pandas as pd
import numpy as np

from data import ROOT, archive, BASE, WINDOWS, read, save, inference


def roster():
    with archive('第11组-多市场研究复算包.zip') as z:
        n=read(z,'results/named_events.csv')
    n=n[n.rel.isin(['registry','title_company'])&n.s_base.gt(0)&n.s_post.notna()].copy()
    assert n.launch.nunique()==1380 and len(n)==2707
    n['t']=pd.PeriodIndex(n.date,freq='M').asi8
    n.publisher=n.publisher.fillna('unknown')
    return n.reset_index(drop=True)


def add_canada(data):
    prices=pd.read_csv(ROOT/'v2/pricing/ca.csv.gz')
    pos=data.ids.get_indexer(prices.id)
    assert pos.min()>=0 and not prices.duplicated(['id','t']).any()
    for key,col in [('ca_price','cad'),('ca_discount','cut'),('ca_share','share')]:
        v=np.full_like(data.values['p'],np.nan)
        v[pos,prices.t-data.origin]=prices[col]
        data.values[key]=v


def labels(data,n):
    """Separate tags from the later outcomes."""
    c=data.c[['launch','old','plot_direct_main','substitute_native','play_close']]
    q=n.merge(c,on=['old','launch'],how='left',validate='1:1')
    q['class']=np.select([
        q.substitute_native.eq(1),q.substitute_native.eq(0)&q.plot_direct_main.eq(1),
        q.substitute_native.eq(0)&q.plot_direct_main.eq(0)&q.play_close.eq(2),
        q.substitute_native.eq(0)&q.plot_direct_main.eq(0)],
        ['sub','story','similar','other'],default='unknown')
    return q


def run(data):
    n=labels(data,roster())
    add_canada(data)
    np.testing.assert_allclose(data.mean(n,"s",BASE),n.s_base,rtol=1e-6)
    np.testing.assert_allclose(data.mean(n,"s",WINDOWS["post"]),n.s_post,rtol=1e-6)
    x=n[['launch','old']].reset_index()
    r=x.merge(x,on='launch')
    r=r[r.old_x<r.old_y].copy()
    a,b=r.index_x.to_numpy(),r.index_y.to_numpy()
    assert r.launch.nunique()==506
    keys=['p','discount','share','ca_price','ca_discount','ca_share']
    delta={k:abs(data.raw(n,k,(-4,12))[a]-data.raw(n,k,(-4,12))[b]) for k in keys}
    metrics={
        'all': np.ones(len(a),dtype=bool),
        'US_observed8':np.isfinite(delta['p'][:,:8]).all(axis=1),
        'both_observed8':np.isfinite(delta['p'][:,:8]+delta['ca_price'][:,:8]).all(axis=1),
        'both_observed17':np.isfinite(delta['p']+delta['ca_price']).all(axis=1),
    }
    for count in [8,17]:
        for method,cols in [('US',keys[:3]),('CA',keys[3:]),('both',keys),
                            ('discounts',[k for k in keys if k not in ('p','ca_price')])]:
            metrics[method+str(count)]=np.logical_and.reduce(
                [np.max(delta[k][:,:count],axis=1)<=1e-7 for k in cols])
    for count in (3,4):
        metrics['both'+str(count)] = np.logical_and.reduce(
            [np.max(delta[k][:,:count],axis=1)<=1e-7 for k in keys])
    out=n.iloc[a][['launch','t','date','new_title','publisher']].reset_index(drop=True)
    for tag,idx in [('first',a),('second',b)]:
        for col in ['old','old_title','class','s_base','s_open','s_post','s_late','s_year']:
            out[tag+'_'+col]=n[col].to_numpy()[idx]
    for k,mask in metrics.items():
        out[k]=mask.astype(int)
    rates={}
    for w in ['open','post','follow']:
        s=data.mean(n,'s',WINDOWS[w])
        change=s-n.s_base.to_numpy()
        log=np.log1p(s)-np.log1p(n.s_base.to_numpy())
        ok=np.isfinite(s[a]+s[b])
        mixed=((change[a]>1e-7)&(change[b]< -1e-7))|((change[b]>1e-7)&(change[a]< -1e-7))
        rates[w+'_mixed']=np.where(ok,100.*mixed,np.nan)
        rates[w+'_absolute_difference']=np.abs(log[a]-log[b])
        out[w+'_mixed']=np.where(ok,mixed.astype(int),np.nan)
    # Use only information observed on both sides of each proposed comparison.
    all_pieces = []
    for screen,universe in [('both8','both_observed8'),('both17','both_observed17'),
                             ('US8','US_observed8'), ('discounts8','both_observed8'),
                             ('discounts17','both_observed17')]:
        exact = metrics[screen]
        common = metrics[universe]
        for label,mask in [('all',common), ('no_repeat',common&~out.duplicated(['t','first_old','second_old'])),
                           ('same_base',common&metrics['both3']),
                           ('same_through_pre',common&metrics['both4'])]:
            if label in ('same_base','same_through_pre') and screen!='both8':
                continue
            for k,v in rates.items():
                candidates = out.loc[mask,['launch','publisher']].assign(y=v[mask],same=exact[mask])
                value = candidates.groupby(['launch','same']).y.mean().unstack().dropna()
                if value.empty or len(value.columns)<2:
                    continue
                issuer = candidates.groupby('launch').publisher.first().loc[value.index]
                all_pieces.append(dict(screen=screen,scope=label,measure=k,
                             same=value[True].mean(),different=value[False].mean(),
                             **inference(value[True]-value[False],issuer)))
    save('twin_comparison',pd.DataFrame(all_pieces),['scope'])
    save('all_twins',out)
    results=[]
    for name,mask in metrics.items():
        for col,y in rates.items():
            selected=out.loc[mask,['launch','publisher']].assign(y=y[mask]).dropna()
            if len(selected):
                launch=selected.groupby('launch').agg(y=('y','mean'),pub=('publisher','first'))
                results.append(dict(screen=name,measure=col,pairs=len(selected),
                          mixed=int((selected.y>0).sum()) if col.endswith('_mixed') else np.nan,
                          **inference(launch.y,launch.pub)))
    # The levels are descriptive. Drop tests against zero.
    save('price_twins',pd.DataFrame(results).drop(columns=['positive','negative','p']))
    # Retain the full monthly ledger for every strict two-country pair.
    ids=np.unique(np.r_[a[metrics['both17']],b[metrics['both17']]])
    detail=n.iloc[ids][['launch','old','new_title','old_title','t','class']].copy()
    rows=[]
    for t in range(-4,13):
        row=detail.assign(relative=t,month=[str(pd.Period(ordinal=int(v+t),freq='M')) for v in detail.t])
        for key in keys+['a','s']:
            row[key]=data.mean(detail,key,(t,t))
        rows.append(row)
    save('twin_months',pd.concat(rows,ignore_index=True))
