"""Audit genre support on the *old* product. Keep missing genre separate."""
from pathlib import Path
import sys
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'forecast'))
from train import read, collect, DATA, pd, np
from score import boot

def main():
    m=read('games_all').set_index('id')
    tag=m.genres.fillna('').map(lambda x:'unknown' if not x else ('action' if 'Action' in x.split('|') else 'outside'))
    q=read('observations')
    j=pd.read_csv(DATA.parent/'results/joint_matches.csv')
    s=q[q.fam.eq(1)&q.s_base.gt(0)&q.s_post.notna()]
    assert len(s)==2707
    samples={'estimated_apps':read('steam_all').id.drop_duplicates(),'active_apps':read('activity_all').id.drop_duplicates(),
        'all_sales_old':s.old,'all_sales_launch':s.launch.drop_duplicates(),'matched_launch':j.launch.drop_duplicates(),
        'matched_old':j.old,'matched_peer':j.peer}
    counts=[]
    for name,ids in samples.items():
        c=ids.map(tag).fillna('unknown').value_counts()
        assert c.sum()==len(ids)
        counts.append(dict(sample=name,rows=len(ids),apps=ids.nunique(),**{k:c.get(k,0) for k in ['action','outside','unknown']}))
    pd.DataFrame(counts).to_csv(OUT/'support.csv',index=False)
    u=collect(q,'activity')
    u['tag']=u.old.map(tag)
    x=pd.read_csv(OUT.parent/'forecast/pred_activity.csv.gz')
    x['tag']=x.old.map(tag)
    intervals=[]
    # Require at least one member and one non-member of the same broad tag. Compare within that subset.
    for who,df in [('action',u[u.tag=='action']),('outside',u[u.tag=='outside']),('unknown',u[u.tag=='unknown'])]+[
          (k,u[u.old.map(m.genres).fillna('').str.split('|',regex=False).map(lambda z:k in z)&(u.tag=='outside')])
          for k in ['Strategy','RPG','Simulation','Adventure','Casual','Sports','Racing']]:
        both=df.groupby('block').fam.transform('nunique').eq(2)
        df=df[both]
        for period in ['pre','open','post']:
            key='a_'+period
            g=df[df[key].notna().groupby(df.block).transform('all')]
            if g.empty:continue
            y=(g[key]>g.a_base+1e-7).astype(float).groupby([g.block,g.fam]).mean().unstack()
            b=g.groupby('block')
            d=(y[1]-y[0]).to_frame()
            lo,hi=boot(d,b.publisher.first())[:,0]
            intervals.append(dict(sample=who,period=period,n=len(g),members=g.fam.sum(),firms=g.publisher.nunique(),
                           blocks=len(d),focal=y[1].mean(),other=y[0].mean(),gap=d.mean().iloc[0],lo=lo,hi=hi))
    pd.DataFrame(intervals).to_csv(OUT/'activity.csv',index=False,float_format='%.10g')
    scores=[]
    for who,df in x.groupby('tag'):
        ok=df.groupby('block').fam.transform('nunique').eq(2)&df.y.notna().groupby(df.block).transform('all')
        for time,h in [('all',df[ok]),('recent',df[ok&(df.date>='2021')])]:
            if h.empty:continue
            f=h.groupby('block')
            models=['blend_history','blend_family','blend_lags','blend_full','rank_full','fam']
            chosen=h[models].ge(f[models].transform('max')-1e-10)
            hit=chosen.mul(h.y,axis=0).groupby(h.block).sum()/chosen.groupby(h.block).sum()
            for k in models:
                ref='blend_lags' if k in ['blend_full','rank_full'] else 'blend_history'
                d=(hit[k]-hit[ref]).to_frame()
                lo,hi=boot(d,f.publisher.first())[:,0]
                scores.append(dict(sample=who,period=time,n=len(h),blocks=len(d),pubs=h.publisher.nunique(),model=k,
                                 hits=hit[k].sum(),rate=hit[k].mean(),reference=ref,gain=d.mean().iloc[0],lo=lo,hi=hi))
    pd.DataFrame(scores).to_csv(OUT/'genre_oos.csv',index=False,float_format='%.10g')
if __name__=='__main__':
    main()
