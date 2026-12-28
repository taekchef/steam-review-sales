"""Retest on identical new monthly-mean and sales menus, training with both histories."""
from data import np,pd,train,CACHE,HERE,panel,metadata,raw
from fit import fit
from score import boot
def main():
    a,s=panel('refresh'),panel('sales')
    join=['block','old','launch','t','fam']
    u=a.merge(s[join+['s_base','s_older','s_open']],on=join,validate='1:1')
    u=u[u.groupby('block').fam.transform('nunique').eq(2)].sort_values(['t','block','old']).reset_index(drop=True)
    xs=train.enrich(u,{j:raw(name).set_index(['id','t'])['mean'] for j,name in [('s','sales'),('a','refresh')]},'both')
    for j in ['a','s']:
        u[j]=(u[j+'_open']>u[j+'_base']+1e-7).astype(float).where(u[j+'_open'].notna())
    preds=[];audit=[]
    for yr,k,tr0,test,purged in train.groups(u,metadata()):
        na,ns=[tr0[tr0[j].notna()].block.nunique() for j in ['a','s']]
        audit.append([yr,k,na,ns,tr0.t.max(),test.t.min(),purged,test.block.nunique(),len(test),min(na,ns)>=24])
        if min(na,ns)<24:continue
        r=test['block publisher date t year old launch age fam outside a s fold'.split()].copy()
        for j in ['a','s']:
            tr=tr0[tr0[j].notna()]
            r[j+'_train']=len(tr)
            r[j+'_end']=tr.t.max()
            assert tr.block.nunique()>=24 and tr.t.max()<=(yr-1970)*12-2
            y=tr[j].to_numpy()
            w=(1/tr.groupby('block').old.transform('size')).to_numpy()
            for v,x in xs.items():
                lr,gb=fit(x,tr,test,y,w/w.mean())
                r[j+'_'+v]=.5*(lr+gb)
        preds.append(r)
    pd.DataFrame(audit,columns='year fold online_train_blocks sales_train_blocks train_end test_start purged blocks rows scored'.split()).to_csv(HERE/'folds_joint.csv',index=False)
    d=pd.concat(preds)
    d.to_csv(HERE/'joint.csv.gz',index=False,float_format='%.12g',compression={'method':'gzip','mtime':0})
    g=d.groupby('block')
    z=g.agg(pub=('publisher','first'),date=('date','first'),year=('year','first'),n=('old','size'),aa=('a','count'),ss=('s','count'))
    out=[]
    for c in ['history','family','lags','full']:
        for j in ['a','s']:
            b=j+'_'+c
            best=d[b].ge(g[b].transform('max')-1e-10)
            z[b]=d[best].groupby('block')[j].mean()
    for mask,label in [(z.year>=2017,'all'),(z.year<2021,'early'),(z.year>=2021,'late')]:
        x=z[mask&z.n.eq(z.aa)&z.n.eq(z.ss)]
        for old,new in [('history','family'),('lags','full')]:
            a=x['a_'+new]-x['a_'+old]
            s=x['s_'+new]-x['s_'+old]
            c=boot(np.array([a,s,a-s]).T,x.pub)
            out.append(dict(period=label,history=old,with_series=new,enrolled=sum(mask),blocks=len(x),rows=x.n.sum(),pub=x.pub.nunique(),
              online0=x['a_'+old].sum(),online1=x['a_'+new].sum(),sales0=x['s_'+old].sum(),sales1=x['s_'+new].sum(),
              online=a.mean(),online_lo=c[0,0],online_hi=c[1,0],sales=s.mean(),sales_lo=c[0,1],sales_hi=c[1,1],
              difference=(a-s).mean(),lo=c[0,2],hi=c[1,2]))
    pd.DataFrame(out).to_csv(HERE/'paired.csv',index=False,float_format='%.9g')
if __name__=='__main__':main()
