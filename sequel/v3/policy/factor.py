"""Complete the 2 x 3 ablation: short/long history crossed with none, flag and interactions."""
from data import train,CACHE,HERE,panel,metadata,pd,np
from fit import fit
from evaluate import read,boot
def estimate(name):
    u=panel(name)
    x=dict(np.load(CACHE/(name+'.npz')))
    extras=x['full'][:,x['lags'].shape[1]:]
    assert np.array_equal(extras[:,0],u.fam)
    models={'long_flag':np.column_stack([x['lags'],extras[:,0]]),
            'short_cross':np.column_stack([x['history'],extras])}
    parts=[]
    for yr,k,base,test,_ in train.groups(u,metadata()):
        if k==0:print(name,yr,flush=True)
        tr=base[base.y.notna()]
        w=(1/tr.groupby('block').old.transform('size')).to_numpy()
        r=test[['block','old']].copy()
        for label,v in models.items():
            l,t=fit(v,tr,test,tr.y.to_numpy(),w/w.mean())
            r[label]=.5*(l+t)
        parts.append(r)
    pd.concat(parts).to_csv(HERE/f'cross_{name}.csv.gz',index=False,float_format='%.12g',compression={'method':'gzip','mtime':0})
def main():
    rows=[]
    for name in ['peak','legacy','sales','refresh']:
        estimate(name)
        g=read(name).merge(pd.read_csv(HERE/f'cross_{name}.csv.gz'),on=['block','old'],validate='1:1')
        g=g[g.groupby('block').y.transform('count')==g.groupby('block').old.transform('size')]
        z=g.groupby('block').agg(year=('year','first'),t=('t','first'),pub=('publisher','first'),date=('date','first'))
        labels=['history','family','short_cross','lags','long_flag','full']
        for k in labels:
            z[k]=g[g[k].ge(g.groupby('block')[k].transform('max')-1e-10)].groupby('block').y.mean()
            z[k+'_bs']=((g[k]-g.y)**2).groupby(g.block).mean()
        for period,w in [('early',z[z.year<2021]),('late',z[z.year>=2021]),('all',z),('extension',z[z.t>=669])]:
            if w.empty:continue
            for a,b in [('family','history'),('short_cross','family'),('short_cross','history'),('long_flag','lags'),('full','long_flag'),('full','lags'),('full','short_cross'),('long_flag','family')]:
                v=np.array([w[a]-w[b],w[a+'_bs']-w[b+'_bs']]).T
                ci=boot(v,w.pub)
                rows.append([name,period,a,b,len(w),w[b].sum(),w[a].sum(),*v.mean(axis=0),*ci[:,0],*ci[:,1]])
    pd.DataFrame(rows,columns='panel period model vs n base hits gain brier_diff lo hi bslo bshi'.split()).to_csv(HERE/'ablation.csv',index=False,float_format='%.10g')
if __name__=='__main__':main()
