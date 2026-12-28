"""逐表复核报告和课件的主要计数。仅用 Python 标准库。"""
import csv,io,statistics as st,pathlib,zipfile
root=pathlib.Path(__file__).resolve().parent
def read(bundle,suffix):
    with zipfile.ZipFile(next(root.glob('*'+bundle+'.zip'))) as z:
        matches=[s for s in z.namelist() if s.endswith(suffix)]
        assert len(matches)==1,(suffix,matches)
        return list(csv.DictReader(io.StringIO(z.read(matches[0]).decode('utf-8-sig'))))
def a(k):return read('-模型复算包',k+'.csv')
def b(k):return read('-用途替代与销量-复算包','results/'+k+'.csv')
def c(k):return read('-剔除大系列与剧情复核','复核表/'+k+'.csv')
def col(rows,k):return [float(r[k]) for r in rows if r[k]!='']
old=a('08发售类型/results/92场发售对照')
assert len(old)==92 and sum(r['与参照比较']=='高于' for r in old)==42 and sum(col(old,'同时超过两线'))==24
witch=[r for r in a('08发售类型/results/games') if r['event']=='10205']
assert sorted(col(witch,'net'))==[6.,134.]
v=a('07模型检验/results/49场逐场核对')
assert len(v)==49 and sum(col(v,'有涨有跌'))==25
assert len(col(v,'任意改总量能否点对'))==22 and sum(col(v,'任意改总量能否点对'))==14 and sum(col(v,'只换真实总量是否点对'))==11
assert [(int(r['增长总份数']),abs(int(r['下滑总份数'])),int(r['净增'])) for r in v if r['编号']=='2282']==[(195,236,-41)]
print('八周主样本、巫师、使命召唤和同场赢家已核对。')
events=b('ru_events')
assert len(events)==112 and len({x['ip'] for x in events})==81 and len(b('ru_products'))==271
annual=[x for x in events if x['kind']=='A']
assert len(annual)==21 and all(float(x['open'])<float(x['base']) for x in annual)
assert round(st.median(float(r['open'])/float(r['base']) for r in annual)*100,1)==40.3
keep=c('其余14场年度换代')
assert len(keep)==14 and len({x['ip'] for x in keep})==8 and sum(col(keep,'behind'))==8
ratios=[float(r['after'])/float(r['base']) for r in keep]
assert max(ratios)<1 and round(st.median(ratios),2)==.5
assert round(st.mean(col(keep,'prior_down'))*100,1)==69.6
f=[x for x in b('same_game') if x['platform']=='all' and x['scope']=='all']
assert sorted(col(f,'units'))==[262,499,499,517]
sc={r['model']:round(float(r['unit_mae']),1) for r in b('ru_scores') if r['isolation']=='publisher' and r['scope']=='all'}
assert (sc['trees_history'],sc['trees_annual'])==(58.6,47.9)
models=c('真实销量82场两种树模型')
out=[round(st.mean(float(r['mae']) for r in models if r['method']==k),1) for k in ('trees_h','trees_a')]
assert len({r['event'] for r in models})==82 and out==[42.1,43.6]
print('四周换代、同款比较和预测误差已核对。')
co={r['feature']:(int(r['losses']),int(r['n'])) for r in b('steam_summary') if r['panel']=='s' and r['scope']=='balanced' and r['metric']=='post'}
assert (co['similar_only'],co['substitute_native'],co['plot_direct'])==((30,60),(13,16),(20,30))
for file,pre,post in [('在线人数21场',48.8,85.7),('估算销量29场',56.3,55.2)]:
    win=c(file)
    assert [round(st.mean(col(win,key))*100,1) for key in ('prior_down','actual_down')]==[pre,post]
full=c('Steam逐条预测及对错')
assert (len(full),len({r['launch'] for r in full}),len({r['game'] for r in full}))==(791,312,355)
for data,expected in ((full,[(151,66),(174,55)]),([r for r in full if r['kept_after_top5']=='True'],[(109,39),(125,39)])):
    for model,e in zip(['same_logit','tree_early'],expected):
        positive=[r for r in data if float(r[model])>.5]
        tp=sum(int(r['actual']) for r in positive)
        assert (tp,len(positive)-tp)==e
print('用途对照、剧情热度和逐条预测已核对。')
