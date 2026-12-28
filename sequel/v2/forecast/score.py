"""Score complete decision sets, bound attrition, and separate changes in who wins a slot."""
from train import OUT, DATA, pd, np
from sklearn.metrics import roc_auc_score

def boot(matrix, groups):
    """Paired changes of equally weighted months, resample whole labels/calendar months."""
    ids, key = np.unique(groups, return_inverse=True)
    rng = np.random.default_rng(111)
    if len(ids)<2:
        return np.full((2,matrix.shape[1]),np.nan)
    weights=rng.multinomial(len(ids),np.ones(len(ids))/len(ids),size=2000)
    total = np.zeros((len(ids),matrix.shape[1]))
    np.add.at(total,key,np.asarray(matrix))
    return np.quantile((weights@total)/(weights@np.bincount(key))[:,None],[.025,.975],axis=0)

def scopes(x):
    return [('all',x), ('early',x[x.date<'2021']),('recent',x[x.date>='2021']),
            ('through_Jun24',x[x.date<'2024-07']),('extension',x[x.date>='2024-07'])]

def legacy():
    data=pd.read_csv(DATA.parent/'results/forecast.csv')
    details=[]
    records=[]
    for task,d in data.groupby('task'):
        d=d.copy()
        d['plain']=(d.history+d.tree_history)/2
        f=d.groupby('block')
        z=f.agg(date=('date','first'),publisher=('publisher','first'),n=('old','size'),
                overall=('actual','mean'),best=('actual','max'),worst=('actual','min'))
        z['member']=d[d.fam==1].groupby('block').actual.mean()
        z['others']=d[d.fam==0].groupby('block').actual.mean()
        for model in ['plain','blend']:
            choice=d[d[model]>=f[model].transform('max')-1e-10]
            assert not choice.block.duplicated().any()
            z=z.join(choice.set_index('block')[['old','fam','actual',model]].add_prefix(model+'_'))
            z[model+'_bs']=((d[model]-d.actual)**2).groupby(d.block).mean()
        z['switch']=(z.plain_old!=z.blend_old)
        z['diff']=z.blend_actual-z.plain_actual
        z['bsdiff']=z.blend_bs-z.plain_bs
        z['task']=task
        details.append(z)
        for when,s in scopes(z)[:3]:
            for cond,u in [('all',s),('changed',s[s.switch]),('into_series',s[(s.plain_fam==0)&(s.blend_fam==1)]),
                           ('mixed',s[s.best!=s.worst]),('other_change',s[s.switch&(s.blend_fam<=s.plain_fam)])]:
                if u.empty:continue
                vals = u[['diff','bsdiff']]
                ci = boot(vals,u.publisher)
                cl = boot(vals,u.date)
                records.append(dict(task=task,scope=when,group=cond,n=len(u),switch=u.switch.sum(),
                    firms=u.publisher.nunique(),size=u.n.mean(),member=u.member.mean(),others=u.others.mean(),
                    old_hit=u.plain_actual.sum(),new_hit=u.blend_actual.sum(),win=u['diff'].gt(0).sum(),
                    loss=u['diff'].lt(0).sum(),gain=u['diff'].mean(),lo=ci[0,0],hi=ci[1,0],cal_lo=cl[0,0],cal_hi=cl[1,0],
                    brier_change=u.bsdiff.mean(),brier_lo=ci[0,1],brier_hi=ci[1,1]))
    pd.concat(details).to_csv(OUT/'legacy_choices.csv',float_format='%.9g')
    pd.DataFrame(records).to_csv(OUT/'legacy_switch.csv',index=False,float_format='%.9g')

def evaluate():
    summary,changes,calibration=[],[],[]
    for mode in ['both','sales','activity']:
        r=pd.read_csv(OUT/f'pred_{mode}.csv.gz')
        for task,h in r.groupby('task'):
            cols=list(h.loc[:,'prior':])
            cols.append('fam')
            scores=h[cols]
            best=scores.ge(scores.groupby(h.block).transform('max')-1e-10)
            prob=best.div(best.groupby(h.block).transform('sum'))
            low=prob.mul(h.y.fillna(0),axis=0).groupby(h.block).sum()
            high=prob.mul(h.y.fillna(1),axis=0).groupby(h.block).sum()
            proper=[k for k in cols if not k.startswith('rank_') and k not in ('fam','base_size')]
            bs=((scores[proper].sub(h.y,axis=0))**2).groupby(h.block).mean()
            info=h.groupby('block').agg(date=('date','first'),publisher=('publisher','first'),n=('y','size'),
                                       seen=('y','count'),rate=('y','mean'))
            for when,block in scopes(info):
                if block.empty:continue
                ok=block[block.seen==block.n]
                if ok.empty:continue
                y=h[h.block.isin(ok.index)]
                w=1/y.groupby('block').old.transform('size')
                hit=low.loc[ok.index]
                err=bs.loc[ok.index]
                base=dict(sample=mode,task=task,scope=when,enrolled=len(block),complete=len(ok),
                          n=len(y),missing=int((block.n-block.seen).sum()),pubs=ok.publisher.nunique(),mean=ok.rate.mean())
                for k in cols:
                    summary.append(dict(**base,model=k,hits=hit[k].sum(),rate=hit[k].mean(),
                        all_lower=low.loc[block.index,k].mean(),all_upper=high.loc[block.index,k].mean(),
                        brier=err[k].mean() if k in proper else np.nan,
                        auc=roc_auc_score(y.y,y[k],sample_weight=w) if y.y.nunique()==2 else np.nan))
                    if k in proper:
                        for b,t in y.groupby(np.minimum((5*y[k]).astype(int),4)):
                            calibration.append(dict(**base,model=k,bin_left=b/5,rows=len(t),mass=w.loc[t.index].sum(),
                             p=np.average(t[k],weights=w.loc[t.index]),actual=np.average(t.y,weights=w.loc[t.index])))
                pairs=[(typ+new,typ+old) for typ in ['logit_','tree_','blend_','rank_']
                       for new,old in [('family','history'),('lags','history'),('full','lags'),('full','family')]]
                pairs += [('blend_full','fam'),('blend_full','prior'),('blend_full','tree_full'),
                          ('blend_full','logit_full'),('rank_full','blend_full'),('blend_family','fam')]
                for metric,values in [('top1',hit),('brier',err)]:
                    comparisons=[(k,l) for k,l in pairs if k in values and l in values]
                    diffs=np.column_stack([values[k]-values[l] for k,l in comparisons])
                    ci=boot(diffs,ok.publisher)
                    ct=boot(diffs,ok.date)
                    for j,(k,l) in enumerate(comparisons):
                        changes.append(dict(**base,metric=metric,model=k,vs=l,diff=diffs[:,j].mean(),
                                            lo=ci[0,j],hi=ci[1,j],month_lo=ct[0,j],month_hi=ct[1,j]))
    for name,rows in [('scores',summary),('changes',changes),('calibration',calibration)]:
        pd.DataFrame(rows).to_csv(OUT/f'{name}.csv',index=False,float_format='%.9g')
if __name__=='__main__':
    legacy()
    evaluate()
