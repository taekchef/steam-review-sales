"""Re-score models directly from observations and recover the paired and single-task results."""
from data import pd,np,raw,metadata,HERE,OUT,BASE
import zipfile
import hashlib

def score(u,p,y):
    m=u[p].ge(u.groupby('block')[p].transform('max')-1e-10)
    return u.loc[m].groupby('block')[y].mean().sum()

def verify():
    scores=pd.read_csv(HERE/'scores.csv')
    z=pd.read_csv(HERE/'joint.csv.gz')
    a=metadata()
    assert a.index.is_unique and len(pd.read_csv(OUT/'calendar.csv.gz'))==25895
    pri=raw('legacy');upd=raw('refresh')
    b=pri.merge(upd,on=['id','t'])
    assert len(b)==270161 and (b.mean_x==b.mean_y).all()
    log=pd.read_csv(HERE/'folds_joint.csv')
    assert log.blocks.sum()==297 and log[log.scored].blocks.sum()==289
    assert (log.scored==(log[['online_train_blocks','sales_train_blocks']].min(axis=1)>=24)).all()
    assert (log.train_end<=(log.year-1970)*12-2).all()
    for panel,count,hit1,hit2 in [('legacy',771,418,461),('sales',742,354,354),('refresh',903,476,515),('peak',2280,1201.5,1235)]:
        r=pd.read_csv(HERE/('pred_'+panel+'.csv.gz'))
        f=pd.read_csv(HERE/('folds_'+panel+'.csv'))
        assert not r.duplicated(['t','old']).any() and (f.train_end <= (f.year-1970)*12-2).all()
        assert f[f.approach=='rolling'].test_rows.sum()==len(r)
        assert (f[f.approach=='frozen'].train_end<=586).all()
        assert r.groupby('block').fam.nunique().eq(2).all()
        assert (r.fold==r.publisher.map(lambda x:int(hashlib.sha256(x.encode()).hexdigest()[:10],16)%5)).all()
        d=raw(panel)
        if panel=='peak':
            b=d.merge(upd,on=['id','t'])
            assert len(b)==313352 and (b.mean_x==b.maximum).sum()==313344
        v=d.set_index(['id','t'])['mean']
        def at(h):return v.reindex(pd.MultiIndex.from_arrays([r.old,r.t-h])).to_numpy()
        base=(at(2)+at(3)+at(4))/3
        y=np.where(np.isnan(at(0)),np.nan,(at(0)>base+1e-7).astype(float))
        np.testing.assert_allclose(r.base,base,rtol=1e-6)
        np.testing.assert_equal(r.y.to_numpy(),y)
        if panel in ('sales','refresh'):
            joint=z.merge(r[['old','t','y','launch','fam']],on=['old','t','launch','fam'],validate='1:1')
            assert len(joint)==len(z)
            np.testing.assert_equal(joint.y.to_numpy(),joint['s' if panel=='sales' else 'a'].to_numpy())
        x=r[r.groupby('block').y.transform('count')==r.groupby('block').old.transform('size')]
        assert count==x.block.nunique() and (r.groupby('block').publisher.nunique()==1).all()
        for col,vv in [('history',hit1),('family',hit2)]:
            assert score(x,col,'y')==vv,(panel,col,score(x,col,'y'),vv)
        u=scores[(scores.panel==panel)&(scores.period=='all')]
        for m in ['history','family','lags','full','market','context','rank_full','tree_full','logit_full']:
            assert abs(score(x,m,'y')-u.loc[u.model==m,'hit'].item())<1e-6
        if panel=='peak':
            p=x.merge(pd.read_csv(HERE/'cross_peak.csv.gz'),on=['block','old'],validate='1:1')
            p=p[p.year>=2021]
            assert [score(p,c,'y') for c in ['history','family','short_cross','lags','long_flag','full']]==[630.5,630,632,655,700,693]
        print(panel,count,hit1,hit2,flush=True)
    assert (z.a_end <= (z.year-1970)*12-2).all() and (z.s_end <= (z.year-1970)*12-2).all()
    x=z[z.groupby('block')[['a','s']].transform('count').min(axis=1)==z.groupby('block').old.transform('size')]
    assert (x.block.nunique(),len(x),x.publisher.nunique())==(287,4715,78)
    for group,hits in [(x,[153,167,155,156]),(x[x.year<2021],[66,76,71,71]),(x[x.year>=2021],[87,91,84,85])]:
        assert [score(group,j+'_'+m,j) for j in ('a','s') for m in ('history','family')]==hits
    assert len(pd.read_csv(HERE/'joint_common.csv'))==203
    qc=pd.read_csv(HERE/'quote_support.csv')
    for key,total,extra in [('us',2989125,1494970),('ca',3502073,1755306)]:
        row=qc[(qc.market==key)&(qc.scope=='outside')].iloc[0]
        assert row.months-row.prior_months==extra
        old=pd.read_csv(BASE.parent/f'v2/pricing/{key}.csv.gz',usecols=['id','t'])
        new=pd.read_csv(OUT/f'{key}_new.csv.gz',usecols=['id','t'])
        price=pd.concat([old,new])
        assert len(price)==total and not price.duplicated(['id','t']).any()
    print('Verified the paired scores, archived labels, overlap, price and time checks.')
if __name__=='__main__':verify()
