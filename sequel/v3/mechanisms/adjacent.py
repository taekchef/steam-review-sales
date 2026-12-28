"""Same-launch, pre-event nearest neighbours. Keep both outcome populations fixed."""
import numpy as np
import pandas as pd
from data import BASE, WINDOWS, save, inference
from channels import flags


def run(data,pred):
    c=data.c.copy()
    flag=flags(c)
    keys=pd.MultiIndex.from_frame(c[['launch','old']])
    c['age']=c.t-c.old_t
    for k in ('a','s'):
        c[k+'_base']=data.mean(c,k,BASE)
        for w in ('early','post'):
            p=pred[(pred.metric==k)&(pred.window==w)].set_index(['launch','old']).reindex(keys)
            c[k+'_'+w]=(p.growth-p.prior).to_numpy()
            c[k+'_'+w+'_gross']=p.growth.to_numpy()
    fields=[k+'_'+w for k in ['a','s'] for w in ('early','post')]
    ok=c[fields+['age']].notna().all(axis=1)&(c.age>0)
    c['prior_price']=data.mean(c,'p',BASE)
    c['post_price']=data.mean(c,'p',WINDOWS['post'])
    b=np.log1p(c[['age','s_base','a_base']].where(ok))
    # A doubling of age has the same weight as a doubling of sales or activity.
    rows=[]
    for focus,comp in [('story','other'),('story','theme'),('sub','no_sub'),
                       ('sub_close','close_only'),('close_only','different')]:
        for i in c[flag[focus]&ok].index:
            g=c[flag[comp]&ok&c.launch.eq(c.launch[i])]
            if not len(g):
                continue
            distance=((b.loc[g.index]-b.loc[i])**2).sum(axis=1)**.5
            j=distance.idxmin()
            rows.append(dict(focus=focus,comparison=comp,launch=c.launch[i],series=c.series[i],
                new=c.new[i],old=c.old[i],work=c.work[i],peer=c.old[j],peer_work=c.work[j],
                i=i,j=j,distance=distance[j],choices=len(g)))
    q=pd.DataFrame(rows)
    i,j=q.i.to_numpy(),q.j.to_numpy()
    for k in ['age','s_base','a_base','prior_price','post_price']:
        q[k]=c[k].to_numpy()[i]
        q['peer_'+k]=c[k].to_numpy()[j]
    for k in fields+[f+'_gross' for f in fields]:
        q[k]=c[k].to_numpy()[i]-c[k].to_numpy()[j]
    save('neighbours',q.drop(columns=['i','j']))
    results=[]
    for key in ['a','s','p']:
        all_values=data.raw(c,key,(-7,6))
        base=data.mean(c,key,BASE)
        period={k:data.mean(c,key,WINDOWS[k]) for k in ['prior','pre','open','early','post','late']}
        y=pd.DataFrame({**period,**{'m'+str(k):all_values[:,k+7] for k in range(-7,7)}})
        # 14 months per title. Prices use log ratios without adding one dollar.
        y=(np.log(y).sub(np.log(base),axis=0) if key=='p' else
           np.log1p(y).sub(np.log1p(base),axis=0))
        change=pd.DataFrame(y.to_numpy()[i]-y.to_numpy()[j],columns=y.columns)
        cols=['focus','comparison','series','launch']
        change=change.join(q[cols]).dropna().groupby(cols).mean().reset_index()
        for (f,g),u in change.groupby(['focus','comparison']):
            for h in y:
                results.append(dict(metric=key,focus=f,comparison=g,window=h,
                    **inference(u[h],u.series)))
    save('trajectories',pd.DataFrame(results),['metric'])
    result=[]
    for name,sample in [('all',q),('each_under_3',q[(
        (np.abs(np.log1p(q[['age','s_base','a_base']].to_numpy())-
         np.log1p(q[['peer_age','peer_s_base','peer_a_base']].to_numpy()))<=np.log(3)).all(axis=1))])]:
        for (f,g),t in sample.groupby(['focus','comparison']):
            for model,extension in [('prior',''),('carry','_gross')]:
                u=t.groupby(['series','launch'])[[k+extension for k in fields]].mean()
                for h in ['early','post']:
                    da=u['a_'+h+extension]; ds=u['s_'+h+extension]
                    for k,v in [('a',da),('s',ds)]:
                        result.append(dict(sample=name,model=model,window=h,metric=k,
                              focus=f,comparison=g,both_below=((da<0)&(ds<0)).sum(),
                              both_above=((da>0)&(ds>0)).sum(),
                              **inference(v,u.index.get_level_values('series'))))
    save('adjacent',pd.DataFrame(result),['sample','model'])
