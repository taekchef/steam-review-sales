"""从逐条预测复核命中数、找回增长的数量和误报。运行方法见同目录说明。"""
from zipfile import ZipFile
import pathlib,csv,io,os,statistics,collections
here=pathlib.Path(__file__).resolve().parent
source=next(pathlib.Path(os.environ.get('B',str(here))).glob('*剔除大系列与剧情复核.zip'))
with ZipFile(source) as z:
    rows=list(csv.DictReader(io.StringIO(z.read('复核表/Steam逐条预测及对错.csv').decode('utf-8-sig'))))
top={k for k,n in collections.Counter(r['publisher'] for r in rows).most_common(5)}
assert all((r['kept_after_top5']=='True')==(r['publisher'] not in top) for r in rows)
out=[]
for k,rr in [('全样本',rows),('去掉前五发行标签',[r for r in rows if r['publisher'] not in top]),('登记系列',[r for r in rows if r['rel']=='registry'])]:
    for method,title in [('same_logit','逻辑回归'),('tree_early','梯度提升树')]:
        score=collections.defaultdict(list)
        hit=collections.Counter()
        for row in rr:
            p=float(row[method])
            y=int(row['actual'])
            hit[y,int(p>.5)]+=1
            score[row['block']].append((p-y)**2)
        tp,tn,fp,fn=hit[1,1],hit[0,0],hit[0,1],hit[1,0]
        print(k,title,len(rr),tp,tn,fp,fn,tp+tn,len(score))
        out.append([k,title,len(rr),tp+fn,tp,fn,tn+fp,tn,fp,tp+tn,round((tp+tn)/len(rr),6),round(tp/(tp+fn),6),len(score),round(statistics.mean(map(statistics.mean,score.values())),6)])
assert [r[9] for r in out]==[500,534,314,330,351,379]
assert [r[4] for r in out]==[151,174,109,125,111,136]
assert out[2][8]==out[3][8]==39
with (here/'预测核查.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow('范围 模型 样本 实际增长 识别增长 漏报 实际未增 判对未增 误报 合计正确 准确率 增长召回率 发行标签月份数 Brier分数'.split())
    w.writerows(out)
