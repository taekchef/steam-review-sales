"""Read the editable slides to keep the transcript and the chart workbook in sync."""
from pathlib import Path
from posixpath import dirname, join, normpath
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT / 'delivery'
PPTX = DELIVERY / '第11组课堂展示V3.pptx'
PAGES = 29
MAIN = 21
CHARTS = (2, 3, 5, 6, 8, 10, 12, 13, 14, 16, 17, 18, 19, 20, 23, 25, 27, 29)


def text(node):
    return ''.join(v.text or '' for v in node.findall('.//{*}t'))


def title(z, i):
    slide = ET.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
    names = {shape.find('.//{*}cNvPr').get('name'): text(shape)
             for shape in slide.findall('.//{*}sp')}
    if i == 1:
        return names['标题上行'] + names['标题下行'] + names['副标题']
    return names['主标题']


def related(z, path, kind):
    folder, file = path.rsplit('/', 1)
    rels = ET.fromstring(z.read(f'{folder}/_rels/{file}.rels'))
    dest, = (rel.get('Target') for rel in rels if rel.get('Type').endswith('/' + kind))
    return normpath(join(dirname(path), dest)).lstrip('/')


def notes(z, i):
    path = related(z, f'ppt/slides/slide{i}.xml', 'notesSlide')
    body, = (shape for shape in ET.fromstring(z.read(path)).findall('.//{*}sp')
             if shape.find('.//{*}ph[@type="body"]') is not None)
    return '\n\n'.join(text(p) for p in body.findall('./{*}txBody/{*}p') if text(p))


def transcript(z):
    lines = ['# ' + title(z, 1), f'第 11 组 · 经济金融机器学习 · 主讲 1–{MAIN} 页，备查 {MAIN+1}–{PAGES} 页']
    for i in range(1, PAGES + 1):
        label = '开场' if i == 1 else title(z, i)
        lines.extend([f'## {i:02d}　{label}', notes(z, i)])
    return '\n\n'.join(lines) + '\n'


def chart(z, i):
    path = related(z, f'ppt/slides/slide{i}.xml', 'chart')
    assert related(z, path, 'package') in z.namelist()
    root = ET.fromstring(z.read(path))
    labels, columns = [], []
    for series in root.findall('.//{*}ser'):
        scatter = series.find('{*}xVal') is not None
        x, y = ('xVal', 'yVal') if scatter else ('cat', 'val')
        cats = [p.text for p in series.findall(f'{{*}}{x}//{{*}}pt/{{*}}v')]
        if scatter:
            cats = list(map(float, cats))
        if not columns:
            columns.append(cats)
        assert columns[0] == cats
        labels.append(series.findtext('.//{*}tx//{*}v'))
        columns.append([float(v.text) for v in series.findall(f'{{*}}{y}//{{*}}pt/{{*}}v')])
    assert len(set(map(len, columns))) == 1 and len(columns[0]) > 0
    return labels, columns


if __name__ == '__main__':
    with ZipFile(PPTX) as package:
        (DELIVERY / '逐页讲稿.md').write_text(transcript(package), encoding='utf-8')
