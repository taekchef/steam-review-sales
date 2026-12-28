"""Forecast sale calendars outside test publishers, then integrate conditional sales probabilities."""
from value import OUT, read, collect, groups, np, pd, enrich, boot, HistGradientBoostingClassifier, LogisticRegression, StandardScaler
from sklearn.metrics import roc_auc_score

def predictors(panel,events):
    """A row is a decision month. At t use at most t-2, plus the known calendar."""
    x=panel.set_index(['id','t'])
    def hist(col):
        return np.column_stack([x[col].reindex(pd.MultiIndex.from_arrays([events.old,events.t-lag])).to_numpy()
                                for lag in range(2,14)])
    p=hist('usd')
    d=hist('cut')
    b=p[:,:3].mean(axis=1)
    ok=np.isfinite(b)
    f=pd.DataFrame({'age':np.log1p(events.age.clip(lower=0)), 'price':np.log(b),
              'recent':np.log(p[:,0]/b), 'slope':np.log(p[:,0]/p[:,2]),'last':d[:,0], 'base':d[:,:3].mean(axis=1),
              'seen':np.isfinite(p).sum(axis=1), 'season':d[:,10], 'seasonPrice':np.log(p[:,10]/b),
              'max':pd.DataFrame(d).max(axis=1),'mean':pd.DataFrame(d).mean(axis=1),
              'low':np.log(pd.DataFrame(p).min(axis=1)/b), 'high':np.log(pd.DataFrame(p).max(axis=1)/b)})
    for k in range(12):
        f['month'+str(k)]=(events.t%12==k).astype(float)
    actual=x.usd.reindex(pd.MultiIndex.from_arrays([events.old,events.t])).to_numpy()
    cut=np.where(np.isfinite(actual)&ok,(actual<.9*b).astype(float),np.nan)
    return f.fillna(-1).to_numpy(),ok,cut

def fit_conditional(x,xte,y,w):
    scaler=StandardScaler().fit(x,sample_weight=w)
    lr=LogisticRegression(C=.04,max_iter=500).fit(scaler.transform(x).clip(-4,4),y,sample_weight=w)
    tree=HistGradientBoostingClassifier(learning_rate=.055,max_iter=65,max_leaf_nodes=6,min_samples_leaf=25,
          l2_regularization=3,random_state=110,early_stopping=False).fit(x,y,sample_weight=w)
    return .5*(lr.predict_proba(scaler.transform(xte).clip(-4,4))[:,1]+tree.predict_proba(xte)[:,1])

def main():
    u=collect(read('observations'),'sales')
    md=read('games_all').set_index('id')
    p=pd.read_csv(OUT/'us.csv.gz')
    ids=set(u.old)|set(u.launch)
    def tags(t):return set(t.dropna().str.split('|',regex=False).explode())-{''}
    ps=tags(md.pub.reindex(list(ids)))
    ips=tags(md.known_ip.reindex(list(ids)))
    pool=md[~md.index.isin(ids)&md.pub.notna()&~md.known_ip.isin(ips)&
             md.pub.fillna('').map(lambda t:ps.isdisjoint(t.split('|')))]
    # Approximately one in four decision months per product, circular calendar offset.
    other=p[p.id.isin(pool.index)&p.t.between(544,646)&((p.t+((p.id//10)*37))%4==0)].copy()
    other['age']=other.t-other.id.map(md.t)
    other=other[other.age>=4].rename(columns={'id':'old'}).reset_index(drop=True)
    assert set(other.old).isdisjoint(ids)
    assert tags(md.pub.reindex(other.old.unique())).isdisjoint(ps)
    a,_,cut=predictors(p,other)
    b,ok,truth=predictors(p,u)
    x=enrich(u,{'s':read('steam_all').set_index(['id','t']).units30},'sales')['full']
    direct=np.column_stack([x,b])
    y=(u.s_open>u.s_base+1e-7).astype(float).where(u.s_open.notna())
    prev=None
    pred=[];log=[]
    for yr,k,train,test,_ in groups(u,md):
        if prev!=yr:
            i=np.where((other.t<=(yr-1970)*12-2)&np.isfinite(cut))[0]
            model=HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=9,learning_rate=.07,
                        min_samples_leaf=50,early_stopping=False,random_state=110).fit(a[i],cut[i])
            prev=yr
            use=other.loc[i]
            log.append(dict(year=yr,n=len(i),titles=use.old.nunique(),through=use.t.max(),
                            publishers=md.pub.reindex(use.old.unique()).str.split('|',regex=False).str[0].nunique()))
        tr=train[np.isfinite(truth[train.index])&train.s_open.notna()]
        te=test[ok[test.index]]
        if te.empty or tr.block.nunique()<24:continue
        r=te[['publisher','block','old','date','fam']].copy()
        it=te.index
        r['y']=y.loc[it]
        r['cut']=truth[it]
        r['q']=model.predict_proba(b[it])[:,1]
        w=(1/tr.groupby('block').old.transform('size')).to_numpy()
        w/=w.mean()
        r['prior_cut']=np.average(truth[tr.index],weights=w)
        for name,arr in [('plain',x),('rich',direct)]:
            r[name]=fit_conditional(arr[tr.index],arr[it],y.loc[tr.index],w)
        # Both counterfactual feature values here are hypothetical inputs, not causal effects.
        xx=np.column_stack([direct[tr.index],truth[tr.index]])
        batch=np.vstack([np.column_stack([direct[it],np.repeat(k,len(it))]) for k in [0.,1.]])
        r['p0'],r['p1']=np.split(fit_conditional(xx,batch,y.loc[tr.index],w),2)
        r['mix']=r.p0+(r.p1-r.p0)*r.q
        r['revealed']=r.p0+(r.p1-r.p0)*r.cut
        pred.append(r)
    result=pd.concat(pred)
    result.to_csv(OUT/'mixture_predictions.csv.gz',index=False,float_format='%.10g',compression={'method':'gzip','mtime':0})
    pd.DataFrame(log).to_csv(OUT/'external_folds.csv',index=False)
    rows=[]
    for name,g in [('ex_ante',result),('observed',result.dropna(subset=['cut'])),
                   ('series',result[result.fam==1]),('late',result[result.date>='2021']),
                   ('observed_late',result[(result.date>='2021')&result.cut.notna()])]:
        g=g.dropna(subset=['y'])
        for target,cols in [('cut',['prior_cut','q']),('y',['plain','rich','mix','revealed'])]:
            v=g[g[target].notna()]
            if not len(v):continue
            w=1/v.groupby('block').old.transform('size')
            for model in cols:
                if v[model].isna().any():continue
                ref={'q':'prior_cut','rich':'plain','mix':'rich','revealed':'mix'}.get(model,model)
                loss=lambda k:((v[k]-v[target])**2).groupby(v.block).mean()
                d=(loss(model)-loss(ref)).to_frame()
                lo,hi=boot(d,v.groupby('block').publisher.first())[:,0]
                tl,th=boot(d,v.groupby('block').date.first())[:,0]
                rows.append(dict(sample=name,target=target,model=model,reference=ref,n=len(v),blocks=v.block.nunique(),
                           firms=v.publisher.nunique(),rate=np.average(v[target],weights=w),brier=loss(model).mean(),
                           auc=roc_auc_score(v[target],v[model],sample_weight=w),change=d.mean().iloc[0],lo=lo,hi=hi,
                           time_lo=tl,time_hi=th))
    pd.DataFrame(rows).to_csv(OUT/'mixture.csv',index=False,float_format='%.9g')
if __name__=='__main__':
    main()
