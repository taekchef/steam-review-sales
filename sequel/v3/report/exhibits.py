"""Extract the numeric displays from the final, editable Office files for the editorial workbook."""
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as et
import json,csv
from deck import CHARTS, PPTX, title, chart
root=Path(__file__).resolve().parents[1]
dist=root/'delivery'
cache=root/'.cache'
cache.mkdir(exist_ok=True)
sources=['mechanisms/twin_months.csv','第 2 节，耐用品需求与各项假说','policy/support.csv','上版 mechanisms/dynamics.csv 及第 4 节','policy/features.py、上版 forecast/train.py','policy/paired.csv、上版 forecast/paired.csv','drift/results/incoming.csv','drift/results/ages.csv、component_ci.csv','policy/joint_bridge.csv','policy/changes.csv、scores.csv','policy/ablation.csv、complement.csv','policy/scores.csv','mechanisms/prediction_errors.csv','mechanisms/mechanisms.csv','mechanisms/mechanisms.csv','mechanisms/timing.csv','上版 allocation/results/scores.csv','markets/results/coverage.csv','markets/results/forecast.csv、ranking.csv','markets/results/contrasts.csv','第 21 节，研究结论']
paper=[]
with ZipFile(next(dist.glob('*.docx'))) as z:
    titles=[x.split('　',1)[1] for x in (root/'report/论文.md').read_text().splitlines() if x.startswith('## ')]
    for i,tab in enumerate(et.fromstring(z.read('word/document.xml')).findall('.//{*}tbl')):
        values=[[''.join(t.text or '' for t in c.findall('.//{*}t')) for c in r.findall('{*}tc')] for r in tab.findall('{*}tr')]
        paper.append([f'表 {i+1}　'+titles[i],sources[i],values])
assert len(paper)==21
files = {
    2: ('增长目标（百分点）', 'policy/paired.csv'),
    3: ('旧作（后三个月相对基期）', 'mechanisms/twin_months.csv'),
    5: ('相对上架月（人）', 'mechanisms/twin_months.csv'),
    6: ('输入特征（增长概率）', 'delivery/287组逐款预测.csv'),
    8: ('模型（增长概率）', 'policy/paired.py、policy/fit.py，2019 年第 3 折复算'),
    10: ('相对上架月（百分点）', '多市场研究复算包 joint_matches.csv、activity_all.csv.gz、steam_all.csv.gz'),
    12: ('时期（次）', 'delivery/287组逐款预测.csv，按上架月和发行标签计分'),
    13: ('调整步骤（百分点）', 'policy/joint_bridge.csv、joint_shift.csv。前两列数值用于绘图，末列列示起点、带符号的变化和终点。'),
    14: ('增长目标（百分点）', 'policy/ablation.csv、complement.csv'),
    16: ('假阳性率', 'policy/pred_refresh.csv.gz。每组等权，右侧三列为对应的真阳性率。'),
    17: ('新作（对数点）', 'mechanisms/within_launch.csv'),
    18: ('窗口（对数绝对误差均值）', 'mechanisms/prediction_errors.csv'),
    19: ('一年后的结果', 'mechanisms/volume_pairs.csv、volume.csv'),
    20: ('模型', 'markets/results/ranking.csv'),
    23: ('样本（百分点）', 'policy/joint_bridge.csv、policy/changes.csv、论文第 7–10 节'),
    25: ('指标与市场（增长概率）', 'policy/quotes.csv'),
    27: ('实付单价（美元）', 'usa/price_mix.csv、price_checks.csv'),
    29: ('系列合计（新作占比中位数及余量）', 'markets/results/allocation.csv')
}
assert tuple(files) == CHARTS
charts = []
with ZipFile(PPTX) as z:
    for i, (axis, src) in files.items():
        names, cols = chart(z, i)
        if i == 13:
            names.append('起止降幅与各步变化')
            cols.append([v * sign for v, sign in zip(cols[2], (1,-1,-1,1,1), strict=True)])
            assert abs(sum(cols[-1][:-1]) - cols[-1][-1]) < 0.01
        charts.append([f'第 {i} 页　' + title(z, i), src, [[axis, *names], *map(list, zip(*cols))]])
rows=[]
for label,path,keep in [('原档',root.parent/'v2/forecast/paired.csv',lambda r:r['term']=='open' and r['model']=='blend_family' and r['metric']=='top1' and r['reference']=='blend_history'),('更新档',root/'policy/paired.csv',lambda r:r['history']=='history')]:
    for r in csv.DictReader(path.open()):
        if not keep(r):continue
        k=r.get('scope') or r['period']
        if k not in ['all','early','recent','late']:continue
        keys=['abefore','aafter','sbefore','safter'] if label=='原档' else ['online0','online1','sales0','sales1']
        rows.append([label+'　'+{'all':'全期','early':'早期','late':'后期','recent':'后期'}[k],int(r['blocks'])]+[int(r[x]) for x in keys])
assert len(rows)==6
(cache/'exhibits.json').write_text(json.dumps([rows,charts,paper],ensure_ascii=False))
print(rows,[(a,c[0]) for a,b,c in charts])
