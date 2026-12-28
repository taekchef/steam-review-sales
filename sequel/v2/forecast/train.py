"""Point-in-time replay on historical Steam listings. No enrollment on future outcomes."""
import os
for var in ('MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[var] = '1'
import hashlib
from pathlib import Path
import pandas as pd
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parent
DATA = OUT.parent / '.cache' / '第11组-多市场研究复算包' / 'data'
def read(name):
    return pd.read_csv(DATA/(name+'.csv.gz'), low_memory=False)

def collect(q, mode):
    # Members may be missing in the target month. Keep those rows.
    ok = q.same_pub.eq(1) & q.publisher.notna()
    measures = {'both':'as','activity':'a','sales':'s'}[mode]
    for m in measures:
        ok &= q[m+'_base'].gt(0)
    last = {'both':653, 'activity':668, 'sales':656}[mode]
    g = q[ok & q.t.between(544,last)].copy()
    g = g.sort_values(['grade','same_dev','launch'],ascending=[False,False,True]).drop_duplicates(['block','old'])
    g = g[g.fam.eq(1) | g.grade.eq(0)]
    g = g[g.groupby('block').fam.transform('nunique')==2]
    g = g.sort_values(['t','block','old']).reset_index(drop=True)
    assert not g.duplicated(['old','t']).any()
    g['year'] = 1970+g.t//12
    g['fold'] = g.publisher.map(lambda x:int(hashlib.sha256(x.encode()).hexdigest()[:10],16)%5)
    g['w'] = 1/g.groupby('block').old.transform('size')
    return g

def enrich(g, panels, mode):
    """All numerical inputs stop at -2. Zero for unobserved contrasts + flags."""
    cal = (g.t%12+1).to_numpy()
    age = np.log1p(g.age)
    plain = {'age':age, 'cos':np.cos(cal*np.pi/6), 'sin':np.sin(cal*np.pi/6),
             'same_dev':g.same_dev}
    extra = {'june':cal==6,'dec':cal==12, 'nov':cal==11,'jan':cal==1}
    interaction = {'family':g.fam,'fam_number':g.fam*(g.kind=='numbered'),
                   'fam_edition':g.fam*g.kind.isin(['new_version','episode_or_extra']),
                   'fam_age':g.fam*(age-3.5)}
    for m in ('as' if mode=='both' else 'a' if mode=='activity' else 's'):
        h = pd.DataFrame({i:np.log1p(panels[m].reindex(pd.MultiIndex.from_arrays([g.old,g.t-i])).values)
                          for i in range(2,14)})
        b = np.log1p(g[m+'_base'])
        early = np.log1p(g[m+'_older'])
        plain.update({m+'_base':b, m+'_slope':h[2]-h[4], m+'_last':h[2]-b,
                      m+'_past':b-early.fillna(b), m+'_missing':early.isna()})
        # Seasonal comparison is the target calendar month one year ago.
        feats = {'mad':h.sub(h.median(axis=1),axis=0).abs().median(axis=1),
                 'rebound':h.median(axis=1)-b, 'high':h.max(axis=1)-b, 'floor':b-h.min(axis=1),
                 'season':h[12]-b, 'yr_seen':h[12].notna(), 'obs':h.count(axis=1),
                 'rank':b.groupby(g.block).rank(pct=True),'dip':h[3]-(h[2]+h[4])/2,
                 'near':h[[2,3,4]].std(axis=1), 'decay':h[2]-h.mean(axis=1)}
        extra.update({m+'_'+key:val for key,val in feats.items()})
        interaction[m+'_fam_base'] = g.fam*(b-b.groupby(g.block).transform('mean'))
    # Features intentionally omit post-launch user tags, realized prices and same-month activity.
    cols = {'history':plain, 'family':dict(plain,family=g.fam),
            'lags':{**plain,**extra}, 'full':{**plain,**extra,**interaction}}
    frames = {k:pd.DataFrame(d).astype(float).fillna(0) for k,d in cols.items()}
    pd.DataFrame([(mode,name,f) for name,d in frames.items() for f in d.columns],
                 columns=['sample','group','feature']).to_csv(OUT/f'features_{mode}.csv',index=False)
    return {k:d.to_numpy() for k,d in frames.items()}

def groups(u, meta):
    pub = meta.pub.fillna('').map(lambda x:frozenset(x.split('|'))-{''}).to_dict()
    ip = meta.known_ip.fillna('').to_dict()
    pubsets = [pub[i]|pub[j] for i,j in zip(u.old,u.launch)]
    ipsets = [{ip[i],ip[j]}-{''} for i,j in zip(u.old,u.launch)]
    for (year,k),test in u[u.year>=2017].groupby(['year','fold']):
        a = test.index
        holdpub = set().union(*(pubsets[i] for i in a))
        holdip = set().union(*(ipsets[i] for i in a))
        holdid = set(test.old)|set(test.launch)
        prior = u[(u.fold!=k)&(u.t <= (year-1970)*12-2)]
        keep = [i for i in prior.index if pubsets[i].isdisjoint(holdpub) and ipsets[i].isdisjoint(holdip)]
        tr = u.loc[keep]
        tr = tr[~(tr.old.isin(holdid)|tr.launch.isin(holdid))]
        assert (set(tr.old)|set(tr.launch)).isdisjoint(holdid)
        assert set(tr.publisher).isdisjoint(test.publisher)
        assert set().union(*(pubsets[i] for i in tr.index)).isdisjoint(holdpub)
        assert set().union(*(ipsets[i] for i in tr.index)).isdisjoint(holdip)
        yield year,k,tr,test,len(prior)-len(tr)

def rank_features(g,y):
    """All winner/loser pairs within a training month. Each informative block has mass one."""
    y = pd.Series(y,index=g.index)
    left,right,w = [],[],[]
    for idx in g.groupby('block').indices.values():
        v = y.to_numpy()[idx]
        p,n = idx[v==1],idx[v==0]
        size = len(p)*len(n)
        if size:
            left.append(np.repeat(p,len(n)))
            right.append(np.tile(n,len(p)))
            w.extend([1/size]*size)
    return np.concatenate(left),np.concatenate(right),np.array(w)

def estimate(x,train,test,y,w,pairs):
    a,b = x[train.index],x[test.index]
    scaler = StandardScaler().fit(a,sample_weight=w)
    z = scaler.transform(a).clip(-4,4)
    zz = scaler.transform(b).clip(-4,4)
    lr = LogisticRegression(C=.04,max_iter=500).fit(z,y,sample_weight=w)
    gb = HistGradientBoostingClassifier(learning_rate=.055,max_iter=65,max_leaf_nodes=6,
             min_samples_leaf=25,l2_regularization=3,random_state=110,early_stopping=False)
    gb.fit(a,y,sample_weight=w)
    # Conditional pairwise logistic loss, strictly no intercept. Score used only for ranking.
    p,n,pw = pairs
    d = z[p]-z[n]
    rank = LogisticRegression(C=.2,max_iter=500,fit_intercept=False).fit(
        np.r_[d,-d],np.r_[np.ones(len(d)),np.zeros(len(d))],sample_weight=np.r_[pw,pw]*.5)
    return lr.predict_proba(zz)[:,1],gb.predict_proba(b)[:,1],rank.decision_function(zz)

def forecast(mode,u,models,meta):
    predictions, logs = [],[]
    measures = {'both':'as','activity':'a','sales':'s'}[mode]
    for yr,k,train,test,purged in groups(u,meta):
        for m in measures:
            for term in (['open','post'] if mode=='both' else ['open']):
                horizon = 3 if term=='post' else 0
                key = m+'_'+term
                tr = train[(train.t+horizon <= (yr-1970)*12-2)&train[key].notna()]
                known = u[key].notna()
                truth = (u[key]>u[m+'_base']+1e-7).astype(float).where(known)
                y = truth.loc[tr.index].to_numpy()
                log = dict(sample=mode,task=key,year=yr,fold=k,train_end=tr.t.max()+horizon,
                           test_start=test.t.min(),removed=purged,train_n=len(tr),train_blocks=tr.block.nunique(),
                           test_n=len(test),test_blocks=test.block.nunique(),test_missing=truth.loc[test.index].isna().sum())
                logs.append(log)
                if tr.block.nunique()<24 or len(np.unique(y))<2:
                    log['status']='warmup'
                    continue
                assert tr.t.max()+horizon <= (yr-1970)*12-2
                w = (1/tr.groupby('block').old.transform('size')).to_numpy()
                w = w/w.mean()
                pairs = rank_features(tr,y)
                log.update(status='ok',comparisons=len(pairs[0]),informative=int(round(pairs[2].sum())))
                r = test[['publisher','date','t','block','old','launch','fam','fold','kind']].copy()
                r['task'] = key
                r['y'] = truth.loc[r.index]
                r['prior'] = np.average(y,weights=w)
                r['base_size'] = u.loc[r.index,m+'_base']
                for group,x in models.items():
                    lr,gb,rank = estimate(x,tr,test,y,w,pairs)
                    r['logit_'+group],r['tree_'+group],r['rank_'+group] = lr,gb,rank
                    r['blend_'+group] = .5*(lr+gb)
                predictions.append(r)
    pd.concat(predictions).to_csv(OUT/f'pred_{mode}.csv.gz',index=False,float_format='%.12g',
                                   compression={'method':'gzip','mtime':0})
    pd.DataFrame(logs).to_csv(OUT/f'folds_{mode}.csv',index=False)

def main():
    q=read('observations')
    meta=read('games_all').set_index('id')
    panels={'s':read('steam_all').set_index(['id','t']).units30,
            'a':read('activity_all').set_index(['id','t'])['mean']}
    spans=[]
    for mode in ['both','sales','activity']:
        u=collect(q,mode)
        print(mode,len(u),u.block.nunique(),flush=True)
        for name,x in [('all',u),('through_Jun24',u[u.t<=653]),('extension',u[u.t>653])]:
            spans.append(dict(sample=mode,scope=name,n=len(x),blocks=x.block.nunique(),pubs=x.publisher.nunique(),
                              members=x.fam.sum(),member_launches=x[x.fam==1].launch.nunique()))
        forecast(mode,u,enrich(u,panels,mode),meta)
    pd.DataFrame(spans).to_csv(OUT/'coverage.csv',index=False)
if __name__=='__main__':
    main()
