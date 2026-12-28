"""Extract the numeric displays from the final, editable Office files for the editorial workbook."""
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as et
import re,json,csv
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
def text(el):return ''.join(x.text for x in el.findall('.//{*}t') if x.text)
charts=[]
with ZipFile(next(dist.glob('*.pptx'))) as z:
    files={2:sources[0],4:'上版 mechanisms/dynamics.csv',6:'policy/paired.csv',8:sources[7],12:sources[12],15:'mechanisms/volume.csv',16:sources[16],18:'markets/results/ranking.csv'}
    for i,src in files.items():
        ref=next(el.attrib['Target'] for el in et.fromstring(z.read(f'ppt/slides/_rels/slide{i}.xml.rels')) if el.attrib['Type'].endswith('/chart'))
        a=et.fromstring(z.read(ref.lstrip('/')))
        title=text(a.find('.//{*}title'))
        cols=[];header=['口径']
        for series in a.findall('.//{*}ser'):
            header.append(series.find('.//{*}tx//{*}v').text)
            cats=[x.text for x in series.findall('.//{*}cat//{*}pt/{*}v')]
            if not cols:cols.append(cats)
            assert cols[0]==cats
            cols.append([float(x.text) for x in series.findall('.//{*}val//{*}pt/{*}v')])
        assert len(set(map(len,cols)))==1 and len(cols[0])
        charts.append([f'第 {i} 页　'+title,src,[header,*map(list,zip(*cols))]])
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
