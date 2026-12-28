"""Evaluate the same frozen scores after imposing pre-period audience floors."""
from evaluate import read,HERE,pd,np,boot
def main():
    rows=[]
    for name in ['refresh','peak','legacy','sales']:
        v=read(name).merge(pd.read_csv(HERE/f'cross_{name}.csv.gz'),on=['block','old'],validate='1:1')
        v=v[v.groupby('block').y.transform('count')==v.groupby('block').y.transform('size')]
        for bound in ([0,100,1000] if name=='sales' else [0,5,20,100]):
            z=v[v.base.ge(bound)]
            z=z[z.groupby('block').fam.transform('nunique')==2]
            m=z.groupby('block').agg(pub=('publisher','first'),year=('year','first'),size=('old','size'))
            for col in ['history','family','lags','long_flag','full']:
                pick=z[z[col]>=z.groupby('block')[col].transform('max')-1e-10]
                m[col]=pick.groupby('block').y.mean()
            for label,g in [('all',m),('early',m[m.year<2021]),('late',m[m.year>=2021])]:
                for a,b in [('history','family'),('lags','long_flag'),('lags','full')]:
                    diff=(g[b]-g[a]).to_numpy()[:,None]
                    rows.append([name,label,bound,len(g),g['size'].sum(),a,b,g[a].sum(),g[b].sum(),diff.mean(),*boot(diff,g.pub)[:,0]])
    pd.DataFrame(rows,columns='panel period min_base blocks n model0 model1 hit0 hit1 gain lo hi'.split()).to_csv(HERE/'scale.csv',index=False,float_format='%.10g')
if __name__=='__main__': main()
