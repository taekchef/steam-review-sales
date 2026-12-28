"""Paired difference of incremental hits with a longer vs shorter history."""
from evaluate import HERE,read,pd,np,boot
def main():
    out=[]
    for name in ['peak','legacy','sales','refresh']:
        g=read(name).merge(pd.read_csv(HERE/f'cross_{name}.csv.gz'),on=['block','old'],validate='1:1')
        g=g[g.groupby('block').y.transform('count')==g.groupby('block').old.transform('size')]
        z=g.groupby('block').agg(year=('year','first'),pub=('publisher','first'),date=('date','first'))
        for k in ['history','family','lags','long_flag']:
            z[k]=g[g[k].ge(g.groupby('block')[k].transform('max')-1e-10)].groupby('block').y.mean()
        for period,w in [('early',z[z.year<2021]),('late',z[z.year>=2021]),('all',z)]:
            a,b=w.family-w.history,w.long_flag-w.lags
            v=(b-a).to_numpy()[:,None]
            out.append([name,period,len(w),a.mean(),b.mean(),v.mean(),*boot(v,w.pub)[:,0],*boot(v,w.date)[:,0]])
    pd.DataFrame(out,columns='panel period groups short long difference lo hi time_lo time_hi'.split()).to_csv(HERE/'complement.csv',index=False,float_format='%.10g')
if __name__=='__main__':main()
