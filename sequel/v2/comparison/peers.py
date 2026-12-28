"""Nearest neighbors outside publisher: match without seeing prices or outcomes at t>=-1."""
import sys
from pathlib import Path
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'forecast'))
from train import pd,np,read
from score import boot

def info(x):
    return {i:set(str(t).split('|'))-{''} for i,t in x.fillna('').items()}

def build():
    q=read('observations')
    fam=q[q.fam==1]
    s=read('steam_all')
    a=read('activity_all')
    meta=read('games_all').set_index('id')
    ids=np.array(sorted(s.id.unique()))
    idx=pd.Series(np.arange(len(ids)),index=ids)
    pub,dev,genres,ip=map(info,[meta.pub,meta.dev,meta.genres,meta.known_ip])
    cat={k:v-{'Indie','Early Access','Free To Play','Utilities','Software Training'} for k,v in genres.items()}
    def mat(x,k):
        return x.pivot(index='id',columns='t',values=k).reindex(index=ids,columns=range(530,669)).to_numpy()
    sales=mat(s,'units30')
    active=mat(a,'mean')
    pr=mat(pd.read_csv(OUT.parent/'pricing/us.csv.gz'),'usd')
    ages=meta.t.reindex(ids).to_numpy()
    rows=[]
    for month,b in fam[fam.t.between(544,653)].groupby('t'):
        t=month-530
        age=month-ages
        raw={}
        for m,y in [('s',sales),('a',active),('p',pr)]:
            base=y[:,t-4:t-1]
            raw[m+'0']=base.mean(axis=1)
            raw[m+'1']=y[:,t-1]
            raw[m+'2']=y[:,t]
            raw[m+'3']=y[:,t+1:t+4].mean(axis=1)
            raw[m+'slope']=np.log1p(base[:,2])-np.log1p(base[:,0])
        # This exclusion uses the observed release calendar and is descriptive only.
        affected=fam.loc[fam.t.between(month-4,month+3),'old'].unique()
        usable=~np.isin(ids,affected)&(age>=4)&(raw['s0']>0)
        for sample in ['sales','joint','sales_price','joint_price']:
            obs=b[b.s_base.gt(0)&b.s_post.notna()]
            h=[np.log1p(age.clip(min=0)),np.log1p(raw['s0']),raw['sslope']]
            if sample.startswith('joint'):
                obs=obs[obs.a_base.gt(0)&obs[['s_open','a_open','a_post']].notna().all(axis=1)]
                h.extend([np.log1p(raw['a0']),raw['aslope']])
            if sample.endswith('_price'):
                h.extend([np.log1p(raw['p0']),raw['pslope']])
            X=np.stack(h,axis=1)
            cand=np.flatnonzero(usable & np.isfinite(X).all(axis=1))
            if sample.startswith('joint'):cand=cand[raw['a0'][cand]>0]
            if not len(cand): continue
            for z in obs.itertuples():
                i=idx[z.old]
                if not np.isfinite(X[i]).all():continue
                if not pub[z.old] or not pub[z.launch] or not cat[z.old]:continue
                ps=pub[z.old]|pub[z.launch]
                ds=dev[z.old]|dev[z.launch]
                fs=ip[z.old]|ip[z.launch]
                d=np.linalg.norm(X[cand]-X[i],axis=1)
                # Stable ID tie break, no adjustment for observed target or realized price.
                for j in np.argsort(d,kind='stable'):
                    k=cand[j]
                    peer=ids[k]
                    if not cat[peer]&cat[z.old] or not pub[peer]:continue
                    if ps&pub[peer] or ds&dev[peer] or fs&ip[peer]:continue
                    row=dict(sample=sample,month=z.date,block=z.block,publisher=z.publisher,launch=z.launch,old=z.old,
                             peer=peer,peer_publisher=sorted(pub[peer])[0],genre='|'.join(sorted(cat[z.old])),
                             rel=z.rel,distance=d[j],kind=z.kind,age=age[i],ref_age=age[k])
                    for name,values in raw.items():
                        row[name]=values[i]
                        row['ref_'+name]=values[k]
                    rows.append(row)
                    break
    result=pd.DataFrame(rows)
    result.to_csv(OUT/'pairs.csv.gz',index=False,compression={'method':'gzip','mtime':0},float_format='%.10g')
    return result

def summary(pairs):
    out=[];bal=[]
    for label,g in pairs.groupby('sample'):
        # Multiple launches can refer to exactly the same pair in a month.
        g=g.sort_values(['distance','launch']).drop_duplicates(['block','old'])
        stable=(g.p2/g.p0).between(.9,1.1)&(g.ref_p2/g.ref_p0).between(.9,1.1)
        subgroups=[('all',g),('dist_le_1',g[g.distance<=1]),('stable',g[stable]),('recent',g[g.month>='2021']),
                   ('unique',g.drop_duplicates(['month','peer'])),('registered',g[g.rel=='registry'])]
        subgroups += [(genre,g[g.genre.str.split('|',regex=False).map(lambda x:genre in x)]) for genre in
                      ['Action','RPG','Adventure','Casual','Simulation','Strategy','Racing','Sports']]
        for scope,x in subgroups:
            if len(x)==0:continue
            for c in ['age','s0','sslope','a0','aslope','p0','pslope']:
                v=x[[c,'ref_'+c]].dropna()
                if not c.endswith('slope'):v=np.log1p(v)
                l,r=v.to_numpy().T
                if len(v)>2 and l.std()+r.std()>0:
                    bal.append(dict(sample=label,scope=scope,name=c,n=len(v),mean=l.mean(),ref=r.mean(),
                               smd=(l.mean()-r.mean())/np.sqrt((l.var()+r.var())/2)))
            m=['s','a'] if label.startswith('joint') else ['s']
            for j,term in enumerate(['pre','open','post'],start=1):
                z=x.dropna(subset=[side+k+str(j) for k in m for side in ('','ref_')])
                if not len(z):continue
                cols={}
                for k in m:
                    for side in ['','ref_']:
                        cols[side+k]=(z[side+k+str(j)]>z[side+k+'0']+1e-7).astype(float)
                    cols[k+'_gap']=cols[k]-cols['ref_'+k]
                if len(m)>1:cols['gap']=cols['a_gap']-cols['s_gap']
                v=pd.DataFrame(cols).groupby(z.block).mean()
                b=z.groupby('block')
                ci=boot(v,b.publisher.first())
                ct=boot(v,b.month.first())
                for col,k in enumerate(v):
                    out.append(dict(sample=label,scope=scope,term=term,metric=k,n=len(z),launches=z.launch.nunique(),
                          old=z.old.nunique(),donors=z.peer.nunique(),firms=z.publisher.nunique(),
                          donor_firms=z.peer_publisher.nunique(),blocks=len(v),mean=v[k].mean(),
                          lo=ci[0,col],hi=ci[1,col],time_lo=ct[0,col],time_hi=ct[1,col]))
    for name,rows in [('balance',bal),('summary',out)]:
        pd.DataFrame(rows).to_csv(OUT/f'{name}.csv',index=False,float_format='%.9g')
if __name__=='__main__':
    summary(build())
