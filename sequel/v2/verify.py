"""Cross-module invariants and main text audit. No raw customer data are needed."""
from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parent
def table(s):
    return pd.read_csv(ROOT/s,low_memory=False)

def pick(s,**kw):
    a=table(s)
    for k,v in kw.items():
        a=a[a[k]==v]
    assert len(a)==1,(s,kw,len(a))
    return a.iloc[0]

def check():
    for sample,task,n,base,new in [('activity','a_open',771,418,461),('sales','s_open',742,354,354),
                                    ('both','a_open',281,146,169),('both','s_open',304,165,162)]:
        f=table('forecast/folds_'+sample+'.csv')
        assert (f.train_end <= (f.year-1970)*12-2).all()
        p=table('forecast/pred_'+sample+'.csv.gz')
        assert not p.duplicated(['old','date','task']).any()
        p=p[p.task==task]
        good=p[p.y.notna().groupby(p.block).transform('all')]
        assert good.block.nunique()==n
        for k,h in [('blend_history',base),('blend_family',new)]:
            selected=good[good[k]>=good.groupby('block')[k].transform('max')-1e-10]
            assert np.isclose(selected.groupby('block').y.mean().sum(),h)
            r=pick('forecast/scores.csv',sample=sample,task=task,scope='all',model=k)
            assert np.isclose(((good[k]-good.y)**2).groupby(good.block).mean().mean(),r.brier)
            assert r.all_lower<=r.all_upper and r.hits==h
    for scope,n,win,loss in [('early',171,36,8),('recent',124,12,13)]:
        row=pick('forecast/legacy_switch.csv',task='a_open',scope=scope,group='all')
        assert (row.n,row.win,row.loss)==(n,win,loss)
    p=table('pricing/price_pairs.csv')
    assert len(p)==959
    for region,count in [('legacy',104),('us',664),('ca',716)]:
        v=p[[region+'old',region+'peer']].dropna()
        assert len(v)==count
    u=p[(p.usold.between(.9,1.1)) & (p.uspeer.between(.9,1.1))]
    assert len(u)==258
    np.testing.assert_allclose(u.groupby('block')[['a','s']].mean().mean(),[.19240636,-.01578545],atol=1e-7)
    for market,n in [('us',968546),('ca',1018450)]:
        price=table('pricing/'+market+'.csv.gz')
        assert len(price)==n and not price.duplicated(['id','t']).any()
        assert price.cut.between(0,100).all() and price.share.between(0,1).all()
    x=table('pricing/mixture_predictions.csv.gz')
    np.testing.assert_allclose(x.mix,x.p0+(x.p1-x.p0)*x.q,atol=1e-8)
    assert len(x.dropna(subset=['cut','y']))==9636
    for model,value in [('plain',.19851),('rich',.20013),('mix',.19884),('revealed',.19199)]:
        h=x.dropna(subset=['cut','y'])
        assert abs(((h[model]-h.y)**2).groupby(h.block).mean().mean()-value)<.00001
    e=pick('comparison/summary.csv',sample='joint',scope='all',metric='gap',term='open')
    assert (e.n,e.blocks,e.firms)==(1278,572,238)
    d=pick('allocation/results/scores.csv',group='all',model='transfer_blend')
    assert (round(d.item_mae),round(d.sales_hit*446),round(d.gain_hit*446))==(4595,351,255)
    b=pick('markets/frozen/buyer_matches.csv',scope='main')
    assert (b.n,b.new_own,b.new_ref,b.old_own,b.old_ref)==(1714,31,5,4,1)
    r=pick('markets/results/retail_summary.csv',sample='nearest',term='post')
    assert (r.events,r.pairs,r.price_both)==(99,465,358)
    jp=pick('markets/results/jp_summary.csv',sample='extended',subset='all')
    assert jp.events==jp.tightup+jp.tightdown+jp.tightunclear==239
    for target,count,h1,h2 in [('new',184,52,54),('catalog',29,12,10)]:
        order=pick('markets/results/us_ranking.csv',target=target,scope='all_folds_all')
        assert (order.opportunities,order.budget,order.positive,order.activity_hits,order.series_hits)==(137788,13943,count,h1,h2)
    z=pick('comparison/activity.csv',sample='outside',period='open')
    assert z.blocks==566 and np.isclose(z.gap,.17178361)
    for model,hits in [('blend_history',256),('blend_family',281)]:
        z=pick('comparison/genre_oos.csv',sample='outside',period='all',model=model)
        assert (z.blocks,z.hits)==(472,hits)
    for task,k,n,a,b in [('activity','all',282,155,174),('activity','recent',115,72,70),
                         ('sales','all',293,124,123),('sales','recent',174,79,79)]:
        z=pick('comparison/editions.csv',task=task,cohort='numbered',period=k)
        assert (z.blocks,z.history,z.family)==(n,a,b)
    for term,n,a,b,c,d in [('open',281,146,169,151,149),('post',256,129,128,161,161)]:
        q=pick('forecast/paired.csv',model='blend_family',metric='top1',term=term,scope='all')
        assert (q.blocks,q.abefore,q.aafter,q.sbefore,q.safter)==(n,a,b,c,d)
        assert np.isclose(q.contrast,((b-a)-(d-c))/n)
    print('Checked forecasts, timing, joint coverage, price mixture, cross-publisher controls, shares and three markets.')

if __name__=='__main__':
    check()
