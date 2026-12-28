"""Relearn all strategies with a forward publisher split, saving every test prediction."""
from data import np,pd,train,CACHE,HERE,panel,metadata,sys
from train import StandardScaler,LogisticRegression,HistGradientBoostingClassifier

def fit(x,tr,test,y,w):
    a,b=x[tr.index],x[test.index]
    scaler=StandardScaler().fit(a,sample_weight=w)
    lr=LogisticRegression(C=.04,max_iter=500).fit(scaler.transform(a).clip(-4,4),y,sample_weight=w)
    tree=HistGradientBoostingClassifier(learning_rate=.055,max_iter=65,max_leaf_nodes=6,
            min_samples_leaf=25,l2_regularization=3,random_state=110,early_stopping=False)
    tree.fit(a,y,sample_weight=w)
    return lr.predict_proba(scaler.transform(b).clip(-4,4))[:,1],tree.predict_proba(b)[:,1]

def run(name):
    u=panel(name)
    xs=dict(np.load(CACHE/(name+'.npz')))
    meta=metadata()
    logs=[];parts=[]
    for yr,k,prior,test,purged in train.groups(u,meta):
        print(name,yr,k,flush=True)
        tr=prior[prior.y.notna()]
        r=test['publisher block date t year fold old launch fam grade kind age base same_dev outside y y10 usprice caprice'.split()].copy()
        for variant in ['rolling','frozen']:
            if variant=='frozen':
                if yr<2019:continue
                tr=tr[tr.t<=586] # 2018-11
            assert tr.t.max() <= (yr-1970)*12-2
            logs.append([yr,k,variant,purged,tr.t.max(),tr.block.nunique(),len(tr),test.t.min(),test.block.nunique(),len(test),test.y.isna().sum()])
            assert tr.block.nunique()>=24 and tr.y.nunique()==2
            y=tr.y.to_numpy()
            w=(1/tr.groupby('block').old.transform('size')).to_numpy()
            w=w/w.mean()
            if variant=='frozen':
                for group in ['history','family']:
                    a,b=fit(xs[group],tr,test,y,w)
                    r['fixed_'+group]=.5*(a+b)
            else:
                pairs=train.rank_features(tr,y)
                for group,x in xs.items():
                    if group in ['lags','full']:
                        a,b,d=train.estimate(x,tr,test,y,w,pairs)
                        r['rank_'+group]=d
                    else:
                        a,b=fit(x,tr,test,y,w)
                    r['logit_'+group],r['tree_'+group]=a,b
                    r[group]=.5*(a+b)
        parts.append(r)
    pd.concat(parts).to_csv(HERE/f'pred_{name}.csv.gz',index=False,float_format='%.12g',compression={'method':'gzip','mtime':0})
    pd.DataFrame(logs,columns='year fold approach purged_before_cut train_end blocks n test_start test_blocks test_rows missing'.split()).to_csv(HERE/f'folds_{name}.csv',index=False)

if __name__=='__main__':
    for n in sys.argv[1:] or ['legacy','sales','refresh','peak']:run(n)
