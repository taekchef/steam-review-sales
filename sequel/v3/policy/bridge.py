"""Same game, task, and month. Separate archive scope, re-estimation and menu effects."""
from evaluate import np,pd,HERE,read,boot,contrast,MODELS
def joint(panel):
    return pd.read_csv(HERE/'joint.csv.gz' if panel=='refresh' else HERE.parents[1]/'v2/forecast/pred_both.csv.gz')

def shared(u):
    return u[u.groupby('block').fam.transform('nunique')==2]
def load(panel):
    if panel=='refresh':
        d=joint(panel)
        d=d.rename(columns={'a':'y','s':'ys','a_history':'history','a_family':'family'})
    else:
        df=joint(panel)
        d=df[df.task=='a_open'].rename(columns={'blend_family':'family','blend_history':'history'})
        d=d.merge(df[df.task=='s_open'][['block','old','y']].rename(columns={'y':'ys'}),on=['block','old'],validate='1:1')
        d['year']=1970+d.t//12
    return d[d.groupby('block').y.transform('count').eq(d.groupby('block').y.transform('size'))&d.groupby('block').ys.transform('count').eq(d.groupby('block').y.transform('size'))].copy()
def hits(u):
    z=u.groupby('block').agg(pub=('publisher','first'),year=('year','first'),n=('old','size'))
    for c in ['history','family']:
        e=u[u[c]>=u.groupby('block')[c].transform('max')-1e-10]
        z[c]=e.groupby('block').y.mean()
    z['diff']=z.family-z.history
    return z
def bridge():
    a=load('legacy')
    b=load('refresh')
    common=shared(a.merge(b,on=['block','old','fam'],suffixes=['_a','_b'],validate='1:1'))
    assert (common.y_a==common.y_b).all() and (common.launch_a==common.launch_b).all()
    rows=[];zz=[]
    # Closing and opening the two menus connects the change, with the restricted pool as bridge.
    for label,v in [('legacy',a),('old_shared',a[a.block.isin(common.block)]),
                    ('old_same',a.merge(common[['old','block']])),('new_same',b.merge(common[['old','block']])),
                    ('new_shared',b[b.block.isin(common.block)]),('refresh',b)]:
        z=hits(v)
        if label in ['old_shared','old_same','new_same','new_shared']:zz.append(z['diff'].rename(label))
        u=z[z.year<2021];w=z[z.year>=2021]
        l,h=contrast(z)
        rows.append([label,len(u),len(w),u.n.sum(),w.n.sum(),u.history.sum(),u.family.sum(),w.history.sum(),w.family.sum(),
                     u['diff'].mean(),w['diff'].mean(),w['diff'].mean()-u['diff'].mean(),l,h])
    pd.DataFrame(rows,columns='step early late n0 n1 history0 family0 history1 family1 gain0 gain1 change lo hi'.split()).to_csv(HERE/'joint_bridge.csv',index=False,float_format='%.9g')
    g=pd.concat(zz,axis=1)
    changes=[]
    for x,y in [('old_shared','old_same'),('old_same','new_same'),('new_same','new_shared'),('old_shared','new_shared')]:
        h=g.join(z[['pub','year']])
        h['diff']=h[y]-h[x]
        u=h[h.year<2021];w=h[h.year>=2021]
        l,r=contrast(h)
        changes.append([x,y,len(u),len(w),u['diff'].mean(),w['diff'].mean(),w['diff'].mean()-u['diff'].mean(),l,r])
    pd.DataFrame(changes,columns='start end n0 n1 early late net lo hi'.split()).to_csv(HERE/'joint_shift.csv',index=False,float_format='%.9g')
    g.join(z[['pub','year']]).to_csv(HERE/'joint_common.csv',float_format='%.9g')
if __name__=='__main__':bridge()
