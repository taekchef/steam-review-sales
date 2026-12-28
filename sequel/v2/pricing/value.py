"""Do old prices help? What if the realized sale calendar were known? Held-out observations."""
import sys
from pathlib import Path
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'forecast'))
from train import (collect,read,enrich,groups,pd,np,DATA,LogisticRegression,
                   HistGradientBoostingClassifier,StandardScaler)
from score import boot

def attach(panel,p):
    z=p.set_index(['id','t'])
    def at(col,i):
        return z[col].reindex(pd.MultiIndex.from_arrays([panel.old,panel.t+i])).to_numpy()
    for key,col in [('p','usd'),('d','cut'),('v','share')]:
        for i in [-4,-3,-2,0]:
            panel[key+str(i)]=at(col,i)
        panel[key+'base']=panel[[key+str(i) for i in [-4,-3,-2]]].mean(axis=1,skipna=False)
    for col in ['conflict','max_age']:
        panel[col]=np.maximum.reduce([at(col,i) for i in [-4,-3,-2,0]])
    return panel

def features(g,x,term):
    prior=np.column_stack([np.log(g.pbase),np.log(g['p-2']/g['p-4']),g.dbase,g['d-2'],g.vbase])
    opening=np.column_stack([np.log(g.p0/g.pbase),g.d0-g.dbase,g.v0-g.vbase])
    current=np.log1p(g.a_open)-np.log1p(g.a_base)
    sales=np.log1p(g.s_open)-np.log1p(g.s_base)
    lag=np.column_stack([x['full'],prior])
    out={'history':x['full'],'past_price':lag,'open_price':np.column_stack([lag,opening])}
    if term=='s_open':
        out['open_activity']=np.column_stack([lag,current])
        out['both']=np.column_stack([lag,current,opening])
    if term=='s_post':
        out['open_activity']=np.column_stack([lag,current])
        out['open_sales']=np.column_stack([lag,sales])
        out['both']=np.column_stack([lag,sales,opening])
        out['all']=np.column_stack([lag,sales,opening,current])
    return out

def fit(x,i,j,y,w):
    a,b=x[i],x[j]
    ss=StandardScaler().fit(a,sample_weight=w)
    lr=LogisticRegression(C=.04,max_iter=500).fit(ss.transform(a).clip(-4,4),y,sample_weight=w)
    tr=HistGradientBoostingClassifier(learning_rate=.055,max_iter=65,max_leaf_nodes=6,min_samples_leaf=25,
             l2_regularization=3,random_state=110,early_stopping=False).fit(a,y,sample_weight=w)
    return (lr.predict_proba(ss.transform(b).clip(-4,4))[:,1]+tr.predict_proba(b)[:,1])/2

def value(q,prices):
    u=attach(collect(q,'both'),prices)
    meta=read('games_all').set_index('id')
    panels={'s':read('steam_all').set_index(['id','t']).units30,
            'a':read('activity_all').set_index(['id','t'])['mean']}
    x=enrich(u,panels,'both')
    # Price-coverage sample for the diagnostic. The unconditioned forecasts are in forecast/.
    observed=u[['pbase','p0','a_open','s_open']].notna().all(axis=1)
    forecasts=[];logs=[]
    for yr,k,train,test,_ in groups(u,meta):
        for task in ['a_open','s_open','s_post']:
            h=3 if task.endswith('post') else 0
            ok=observed & u[task].notna()
            tr=train.loc[ok.loc[train.index] & (train.t+h<=(yr-1970)*12-2)]
            te=test.loc[ok.loc[test.index]]
            if te.empty or tr.block.nunique()<24:continue
            assert tr.t.max()+h <= (yr-1970)*12-2
            logs.append(dict(year=yr,fold=k,task=task,n=len(tr),blocks=tr.block.nunique(),test=len(te),end=tr.t.max()+h))
            y=(u[task]>u[task[0]+'_base']+1e-7).astype(int)
            r=te[['publisher','block','old','date','fam','max_age','conflict','pbase','p0','dbase','d0']].copy()
            r['task']=task
            r['y']=y.loc[te.index]
            w=(1/tr.groupby('block').old.transform('size')).to_numpy()
            for tag,xx in features(u,x,task).items():
                r[tag]=fit(xx,tr.index,te.index,y.loc[tr.index],w/w.mean())
            forecasts.append(r)
    z=pd.concat(forecasts)
    z.to_csv(OUT/'pred.csv.gz',index=False,compression={'method':'gzip','mtime':0},float_format='%.10g')
    pd.DataFrame(logs).to_csv(OUT/'folds.csv',index=False)
    scores=[]
    for task,g in z.groupby('task'):
        for label,f in [('all',g),('related',g[g.fam==1]),('early',g[g.date<'2021']),('recent',g[g.date>='2021']),
                        ('clean',g[g.conflict.eq(0)&g.max_age.lt(90)])]:
            for group in ['all','recent'] if label=='related' else ['all']:
                a=f if group=='all' else f[f.date>='2021']
                v=a.loc[:,'history':].dropna(how='all',axis=1)
                err=v.sub(a.y,axis=0).pow(2).groupby(a.block).mean()
                refs={'past_price':'history','open_price':'past_price','open_activity':'past_price',
                      'open_sales':'past_price','both':'open_activity' if task=='s_open' else 'open_sales','all':'both'}
                for name in err:
                    base=refs.get(name,'history')
                    d=err[[name]].sub(err[base],axis=0)
                    pub=a.groupby('block').publisher.first()
                    lo,hi=boot(d,pub)[:,0]
                    lt,ht=boot(d,a.groupby('block').date.first())[:,0]
                    scores.append(dict(task=task,scope=label if group=='all' else 'related_recent',
                                blocks=len(err),n=len(a),pubs=pub.nunique(),model=name,vs=base,brier=err[name].mean(),
                                delta=d.mean().iloc[0],lo=lo,hi=hi,time_lo=lt,time_hi=ht))
    pd.DataFrame(scores).to_csv(OUT/'scores.csv',index=False,float_format='%.9g')

def audit(q,us):
    base=OUT.parent/'.cache'
    old=pd.read_csv(base/'data/quotes.csv.gz')
    sor=pd.read_csv(OUT/'sorokin.csv.gz')
    ca=pd.read_csv(OUT/'ca.csv.gz')
    j=pd.read_csv(DATA.parent/'results/joint_matches.csv')
    j['t']=(j.month.str[:4].astype(int)-1970)*12+j.month.str[5:].astype(int)-1
    series=q[q.fam.eq(1)&q.s_base.gt(0)&q.s_post.notna()]
    joint=series[series.a_base.gt(0)&series[['s_open','a_open','a_post']].notna().all(axis=1)]
    tall=[]
    for name,p,col in [('legacy',old,'usd'),('us',us,'usd'),('us_clean',us[(us.conflict==0)&(us.max_age<90)],'usd'),
                       ('ca',ca,'cad'),('sorokin',sor,'price')]:
        ix=p.set_index(['id','t'])[col]
        assert ix.index.is_unique
        def mask(d,cols,post):
            return np.logical_and.reduce([pd.MultiIndex.from_arrays([d[k],d.t+i]).isin(ix.index)
                        for k in cols for i in ([-4,-3,-2,0]+([1,2,3] if post else []))])
        for post in [False,True]:
            for pop,g,cols in [('all_sales',series,['old']),('joint',joint,['old']),('matched',j,['old','peer'])]:
                a=g[mask(g,cols,post)]
                tall.append(dict(source=name,months=len(p),apps=p.id.nunique(),post=post,sample=pop,
                         total=len(g),covered=len(a),events=a.launch.nunique(),firms=a.publisher.nunique()))
    pd.DataFrame(tall).to_csv(OUT/'coverage.csv',index=False)
    checks=[]
    for tag,other in [('legacy',old),('sorokin',sor.rename(columns={'price':'usd'}))]:
        v=us.merge(other,on=['id','t'],validate='1:1')
        v=v[v.usd_y>0]
        diff=(v.usd_x/v.usd_y-1).abs()
        checks.append(dict(source=tag,n=len(v),games=v.id.nunique(),within_5pct=(diff<=.05).mean(),
                      within_10pct=(diff<=.10).mean(),median_abs_rel=diff.median(),p90_abs_rel=diff.quantile(.9)))
    pd.DataFrame(checks).to_csv(OUT/'agreement.csv',index=False)
    # Same observations and repeated games in CAD and USD. No currency conversion needed.
    rows=[]
    for code,p in [('us',us),('ca',ca.rename(columns={'cad':'usd'})),('legacy',old.assign(cut=0,share=0,conflict=0,max_age=0))]:
        for k in ['old','peer']:
            v=attach(pd.DataFrame({'old':j[k],'t':j.t}),p)
            j[code+k]=v.p0/v.pbase
        for m in ['a','s']:
            j[m]=(j[m+'_open']>j[m+'_base']+1e-7).astype(int)-(j['ref_'+m+'_open']>j['ref_'+m+'_base']+1e-7).astype(int)
    for region in ['us','ca','legacy','both']:
        def ratio(k):
            r=j[('us' if region=='both' else region)+k]
            state=np.select([r<.9,r<=1.1,r>1.1],['down','flat','up'],'missing')
            if region=='both':
                s=j['ca'+k]
                same=state==np.select([s<.9,s<=1.1,s>1.1],['down','flat','up'],'missing')
                state=np.where(same,state,'missing')
            return state
        ix,iy=ratio('old'),ratio('peer')
        for x in ['down','flat','up']:
            for y in ['down','flat','up']:
                z=j[(ix==x)&(iy==y)]
                if z.empty:continue
                d=z.groupby('block')[['a','s']].mean()
                ci=boot(d,z.groupby('block').publisher.first())
                rows.append(dict(region=region,own=x,peer=y,n=len(z),blocks=len(d),firms=z.publisher.nunique(),
                                 activity=d.a.mean(),a_lo=ci[0,0],a_hi=ci[1,0],sales=d.s.mean(),s_lo=ci[0,1],s_hi=ci[1,1]))
    pd.DataFrame(rows).to_csv(OUT/'cross_region.csv',index=False,float_format='%.9g')
    j[['block','old','peer','usold','uspeer','caold','capeer','legacyold','legacypeer','a','s']].to_csv(
        OUT/'price_pairs.csv',index=False,float_format='%.9g')

if __name__=='__main__':
    prices=pd.read_csv(OUT/'us.csv.gz')
    source=read('observations')
    audit(source,prices)
    value(source,prices)
