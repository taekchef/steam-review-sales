"""Directly test the gain contrast, using identical candidates and paired resamples."""
from score import pd, np, OUT, boot

def main():
    x=pd.read_csv(OUT/'pred_both.csv.gz')
    keys=['block','publisher','date','fold','old','launch','fam']
    y=x.pivot(index=keys,columns='task',values='y')
    assert len(y)*4==len(x)
    groups=y.notna().groupby(level='block').all()
    comparisons=[('blend_family','blend_history'),('blend_full','blend_lags'),
                 ('tree_family','tree_history'),('logit_family','logit_history'),
                 ('rank_family','rank_history')]
    log=[]
    for term in ['open','post']:
        tasks=['a_'+term,'s_'+term]
        ok=groups[tasks].all(axis=1)
        d=x[x.task.isin(tasks)&x.block.isin(ok[ok].index)]
        b=d.groupby(['block','task'])
        size=b.size().unstack()
        assert size[tasks[0]].equals(size[tasks[1]])
        meta=d.groupby('block').agg(date=('date','first'),pub=('publisher','first'))
        meta['n']=size[tasks[0]]
        for model,base in comparisons:
            for metric in ['top1','brier']:
                if metric=='brier' and model.startswith('rank'):continue
                z=meta.copy()
                for k,label in [(base,'before'),(model,'after')]:
                    if metric=='top1':
                        keep=d[d[k]>=b[k].transform('max')-1e-10]
                        r=keep.groupby(['block','task']).y.mean().unstack()
                    else:
                        r=((d[k]-d.y)**2).groupby([d.block,d.task]).mean().unstack()
                    for task in tasks:
                        z[task[0]+label]=r[task]
                assert not z.isna().any().any()
                for scope,r in [('all',z),('early',z[z.date<'2021']),('recent',z[z.date>='2021'])]:
                    # Positive is always an improvement: lower Brier, higher hit rate.
                    sign=1 if metric=='top1' else -1
                    a=sign*(r.aafter-r.abefore)
                    s=sign*(r.safter-r.sbefore)
                    changes=np.column_stack([a,s,a-s])
                    ci,ct=boot(changes,r.pub),boot(changes,r.date)
                    row=dict(term=term,scope=scope,metric=metric,model=model,reference=base,blocks=len(r),
                             n=r.n.sum(),pubs=r.pub.nunique())
                    for k in ['abefore','aafter','sbefore','safter']:
                        row[k]=r[k].sum() if metric=='top1' else r[k].mean()
                    for i,name in enumerate(['a','s','contrast']):
                        row.update({name:changes[:,i].mean(),name+'_lo':ci[0,i],name+'_hi':ci[1,i],
                                    name+'_time_lo':ct[0,i],name+'_time_hi':ct[1,i]})
                    log.append(row)
    result=pd.DataFrame(log)
    result.to_csv(OUT/'paired.csv',index=False,float_format='%.10g')
    print(result.query('model=="blend_family"').iloc[:,[0,1,2,5,8,9,10,11,22,23,24]].round(5).to_string(index=False))
if __name__=='__main__':
    main()
