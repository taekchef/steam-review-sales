"""Common price and quantity features, all computed no later than t-2."""
from data import np,pd,OUT,BASE,train,CACHE,HERE,panel,raw,metadata
def merge_quotes(market):
    return pd.concat([pd.read_csv(BASE.parent/'v2/pricing'/f'{market}.csv.gz'),
                      pd.read_csv(OUT/f'{market}_new.csv.gz')],ignore_index=True)
def features(name):
    m=metadata()
    u=panel(name)
    mode='sales' if name=='sales' else 'activity'
    series=raw(name).set_index(['id','t'])['mean']
    x=train.enrich(u,{mode[0]:series},mode)
    lags=x['lags']
    more=pd.DataFrame({'age2':np.log1p(u.age)**2,'launches':np.log1p(u.groupby('block').old.transform('size')),
           'young':(u.age<24).astype(int),'nonact':u.outside})
    # Some static genre entries were collected retrospectively, omit them from main scores.
    more=more.drop(columns='nonact')
    for market,unit in [('us','usd'),('ca','cad')]:
        price=pd.read_pickle(CACHE/(market+'.pkl'))
        def history(key):
            return pd.DataFrame({i:price[key].reindex(pd.MultiIndex.from_arrays(
                [u.old,u.t-i])).values for i in (2,3,4,5,6,7,8,9,10,11,12,13)})
        p=history(unit)
        cut=history('share')
        base=p[[2,3,4]].mean(axis=1,skipna=False)
        more[market+'observed']=p.count(axis=1)
        more[market+'history']=np.log(base)
        more[market+'slope']=np.log(p[2]/p[4])
        more[market+'low']=np.log(p.min(axis=1)/base)
        more[market+'high']=np.log(p.max(axis=1)/base)
        more[market+'days']=cut[[2,3,4]].mean(axis=1)
        more[market+'previous']=cut[12]
        more[market+'typical']=cut.mean(axis=1)
        more[market+'last']=cut[2]
        u[market+'price']=base
    fam=u.fam
    old=u.old.map(m.t)
    rel=pd.DataFrame({'fam':fam,'numbered':fam*u.kind.eq('numbered'),'edition':fam*u.kind.eq('new_version'),
           'addon':fam*u.kind.eq('episode_or_extra'),'registered':fam*u.grade.eq(4),
           'dev':fam*u.same_dev,'age':fam*(np.log1p(u.age)-3.5),'young':fam*u.age.lt(24),
           'share':fam*u.groupby('block').fam.transform('mean'),
           'others':fam*np.log(u.groupby('block').fam.transform('sum')),
           'size':fam*u.groupby('block').base.rank(pct=True),
           'discount':fam*more['usdays'].fillna(0)})
    x['market']=np.column_stack([lags,more.fillna(-1)])
    x['context']=np.column_stack([x['market'],rel])
    np.savez(CACHE/(name+'.npz'),**x)
    u.to_pickle(CACHE/(name+'.pkl'))
def build():
    meta=metadata()
    ids=set()
    for name in ('legacy','sales','refresh','peak'):ids.update(panel(name).old)
    stats=[]
    for market in ['us','ca']:
        a=merge_quotes(market)
        assert not a.duplicated(['id','t']).any()
        keep=a[a.id.isin(ids)&a.conflict.eq(0)].set_index(['id','t'])
        keep.to_pickle(CACHE/(market+'.pkl'))
        meta['outside']=meta.genres.map(lambda s: -1 if not s else int('Action' not in s.split('|')))
        for group,df in [('all',a),('outside',a[a.id.map(meta.outside)==1]),('outside_clean',a[(a.id.map(meta.outside)==1)&(a.conflict==0)&(a.max_age<90)])]:
            k0=len(pd.read_csv(BASE.parent/'v2/pricing'/f'{market}.csv.gz',usecols=['t']))
            old=df[df.index<k0]
            stats.append([market,group,df.id.nunique(),len(df),old.id.nunique(),len(old),df.t.max()])
        del a,keep
    pd.DataFrame(stats,columns='market scope games months prior_games prior_months last'.split()).to_csv(HERE/'quote_support.csv',index=False)
    for name in ['legacy','sales','refresh','peak']:
        print('Features',name,flush=True)
        features(name)
if __name__=='__main__':build()
