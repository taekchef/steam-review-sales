"""Paired scores, attrition bounds, direct period contrasts and same-calendar restrictions."""
from data import np,pd,train,CACHE,HERE,raw,metadata
from score import boot,roc_auc_score
MODELS='history family lags full market context'.split()
GAPS=[('family','history'),('lags','history'),('full','lags'),('full','family'),('market','lags'),('context','market'),('context','full'),
      ('logit_family','logit_history'),('tree_family','tree_history'),('rank_full','rank_lags'),('rank_full','full'),('full','tree_full'),
      ('full','logit_full'),('family','fam'),('family','random'),('bonus5','history'),('bonus10','history'),('fixed_family','fixed_history')]
S=[];B=[];W=[];D=[];P=[];C=[]
def read(name):
    return pd.read_csv(HERE/f'pred_{name}.csv.gz')
def placed(d):
    d=d.copy()
    d['random']=1.
    d['bonus5']=d.history+.05*d.fam
    d['bonus10']=d.history+.1*d.fam
    g=d.groupby('block')
    cols=['random','fam','base','bonus5','bonus10']+[c for c in d if c in MODELS or c.startswith(('logit_','tree_','rank_','fixed_'))]
    probs=[c for c in cols if c not in ['random','fam','base','bonus5','bonus10'] and not c.startswith('rank_')]
    best=d[cols].ge(g[cols].transform('max')-1e-10).astype(float)
    prob=best/best.groupby(d.block).transform('sum')
    total=lambda x:x.groupby(d.block).sum(min_count=1)
    z=g.agg(pub=('publisher','first'),date=('date','first'),year=('year','first'),n=('old','size'),valid=('y','count'),t=('t','first'))
    z['member']=d[d.fam==1].groupby('block').y.mean()
    for key,f in [('lo_',total(prob.mul(d.y.fillna(0),axis=0))),('hi_',total(prob.mul(d.y.fillna(1),axis=0))),
                  ('bs_',((d[probs].sub(d.y,axis=0))**2).groupby(d.block).mean()),
                  ('hit10_',total(prob.mul(d.y10,axis=0)))]:z=z.join(f.add_prefix(key))
    for k in MODELS[:2]:
        z[k+'_old']=d[best[k].eq(1)].groupby('block').old.first()
        z[k+'_fam']=total(prob[k]*d.fam)
    return z,cols,probs,d
def metrics(name,d):
    z,cols,probs,h=placed(d)
    ok=z[z.n==z.valid].copy()
    ok.to_csv(CACHE/f'choices_{name}.csv',float_format='%.12g')
    scopes={'all':z,'early':z[z.year<2021],'late':z[z.year>=2021],'mid':z[z.t.between(612,646)],
        'overlap':z[z.t.between(612,668)],'extension':z[z.t>=669],'2019_20':z[z.year.between(2019,2020)],'after_peak':z[z.t.between(647,668)]}
    scopes.update({str(k):q for k,q in z.groupby('year')})
    for label,x in scopes.items():
        if not len(x):continue
        g=x[x.n==x.valid]
        if not len(g):continue
        u=h[h.block.isin(g.index)]
        m=u[u.fam.eq(1)]
        e={'panel':name,'period':label,'enrolled':len(x),'blocks':len(g),'pub':g.pub.nunique(),'rows':len(u),
           'member':len(m),'young':sum(m.age<24),'age':m.age.median(),'nonact':sum(m.outside==1)}
        w=1/u.groupby('block').old.transform('size')
        for k in cols:
            if g['lo_'+k].isna().any():continue
            S.append(dict(**e,model=k,hit=g['lo_'+k].sum(),rate=g['lo_'+k].mean(),hit10=g['hit10_'+k].mean(),
                          brier=g['bs_'+k].mean() if k in probs else np.nan,
                          auc=roc_auc_score(u.y,u[k],sample_weight=w) if u.y.nunique()==2 else np.nan,
                          lower=x['lo_'+k].mean(),upper=x['hi_'+k].mean()))
        pairs=[(a,b) for a,b in GAPS if g['lo_'+a].notna().all()]
        for key in ['lo_','bs_','hit10_']:
            keep=[(a,b) for a,b in pairs if key+a in g and key+b in g]
            v=np.column_stack([g[key+a]-g[key+b] for a,b in keep])
            ci=boot(v,g.pub);ct=boot(v,g.date)
            for j,(a,b) in enumerate(keep):
                B.append(dict(panel=name,period=label,measure={'lo_':'hit','bs_':'brier','hit10_':'hit10'}[key],model=a,vs=b,
                            blocks=len(g),diff=v[:,j].mean(),lo=ci[0,j],hi=ci[1,j],month_lo=ct[0,j],month_hi=ct[1,j],
                            lower=(x['lo_'+a]-x['hi_'+b]).mean() if key=='lo_' else np.nan,
                            upper=(x['hi_'+a]-x['lo_'+b]).mean() if key=='lo_' else np.nan))
    return ok
def contrast(x):
    lab=x.pub
    ids,key=np.unique(lab,return_inverse=True)
    counts=np.random.default_rng(1103).multinomial(len(ids),np.ones(len(ids))/len(ids),2000)
    def period(mask):
        ix=key[mask]
        wt=counts[:,ix]
        return wt@x.loc[mask,'diff'].to_numpy()/np.maximum(wt.sum(axis=1),1)
    return np.quantile(period(x.year>=2021)-period(x.year<2021),[.025,.975])
def check(name,d,scope,before='history',after='family'):
    if not len(d):return
    v=d[d.groupby('block').fam.transform('nunique')==2].copy()
    if not len(v):return
    z=v.groupby('block').agg(pub=('publisher','first'),year=('year','first'),n=('old','size'))
    for c in [before,after]:
        e=v[v[c]>=v.groupby('block')[c].transform('max')-1e-10]
        z[c]=e.groupby('block').y.mean()
    z['diff']=z[after]-z[before]
    assert not z.isna().any().any()
    a=z[z.year<2021];b=z[z.year>=2021]
    if not len(a) or not len(b):return
    lo,hi=contrast(z)
    D.append([name,scope,len(a),len(b),a[before].sum(),a[after].sum(),b[before].sum(),b[after].sum(),a['diff'].mean(),b['diff'].mean(),
              b['diff'].mean()-a['diff'].mean(),lo,hi])
def contemporaneous(name,v):
    for market,unit in [('us','usd'),('ca','cad')]:
        q=pd.read_pickle(CACHE/(market+'.pkl'))
        contempor=q[unit].reindex(pd.MultiIndex.from_arrays([v.old,v.t])).to_numpy()
        r=v.copy()
        r['ratio']=contempor/v[market+'price']
        r['move']=np.select([r.ratio.le(.9),r.ratio.ge(1.1),r.ratio.notna()],['cut','rise','stable'],default='unknown')
        for label,z in [('all',r),('outside',r[r.outside==1])]:
            for move,a in z.groupby('move'):
                a=a[a.groupby('block').fam.transform('nunique').eq(2)]
                if not len(a):continue
                x=a.groupby(['block','fam']).y.mean().unstack()
                f=a.groupby('block').publisher.first()
                val=(x[1]-x[0]).to_numpy()[:,None]
                l,u=boot(val,f)[:,0]
                P.append([name,market,label,move,len(x),len(a),f.nunique(),x[1].mean(),x[0].mean(),val.mean(),l,u])
def main():
    ids=set(raw('legacy').id)
    for name in ['legacy','sales','refresh','peak']:
        d=read(name)
        print(name,flush=True)
        if name in ['legacy','sales']:
            src='activity' if name=='legacy' else 'sales'
            orig=pd.read_csv(HERE.parents[1]/f'v2/forecast/pred_{src}.csv.gz')
            for k in ['old','t','fam','y']+MODELS[:4]:
                np.testing.assert_allclose(d[k],orig[k if k in ['old','t','fam','y'] else 'blend_'+k],rtol=1e-7,atol=1e-10)
        z=metrics(name,d)
        v=d[d.block.isin(z.index)]
        assert v.y.notna().all()
        contemporaneous(name,v)
        for key,part in [('all',v),('until23',v[v.t<=646]),('until25',v[v.t<=668]),('action',v[v.outside==0]),('nonaction',v[v.outside==1]),
                         ('mature',v[v.age>=24]),('old_universe',v[v.old.isin(ids)&(v.t<=668)]),('2019_on',v[v.year>=2019])]:
            check(name,part,key)
        check(name,v[v.year>=2019],'frozen','fixed_history','fixed_family')
        check(name,v,'full','lags','full')
        check(name,v,'context','market','context')
        for cutoff in [646,668]:
            if name=='peak' and cutoff>646:continue
            w=v[v.old.isin(ids)&(v.t<=cutoff)]
            w=w[w.groupby('block').fam.transform('nunique')==2]
            common=v[v.block.isin(w.block)]
            check(name,w,'fixed_narrow_'+str(cutoff))
            check(name,common,'fixed_all_'+str(cutoff))
        if name=='legacy':legacy=v
        if name=='refresh':
            pairidx=legacy.merge(v,on=['block','old','fam'],suffixes=['_old','_new'])
            pairidx=pairidx[pairidx.groupby('block').fam.transform('nunique')==2]
            assert (pairidx.y_old==pairidx.y_new).all()
            for key,w in [('legacy',legacy),('refresh',v)]:
                check(key,w[w.block.isin(pairidx.block)],'bridge_all')
                check(key,w.merge(pairidx[['old','block']],on=['old','block']),'bridge_narrow')
        for label,w in [('early',z[z.year<2021]),('late',z[z.year>=2021])]:
            for mode,g in [('all',w),('switch',w[w.history_old!=w.family_old]),('into',w[(w.history_fam==0)&(w.family_fam==1)])]:
                delta=g.lo_family-g.lo_history
                W.append([name,label,mode,len(g),sum(delta>0),sum(delta<0),delta.sum(),delta.mean(),g.member.mean()])
    for nm,rows,col in [('scores',S,None),('changes',B,None),('restrictions',D,'panel sample n0 n1 hist0 fam0 hist1 fam1 gain0 gain1 drift lo hi'),
                       ('quotes',P,'panel market sample change n rows pubs member nonmember gap lo hi'),
                       ('switch',W,'panel period sample n win loss extra gain member')]:
        pd.DataFrame(rows,columns=col.split() if col else None).to_csv(HERE/(nm+'.csv'),index=False,float_format='%.10g')
if __name__=='__main__':main()
