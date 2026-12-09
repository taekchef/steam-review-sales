#!/usr/bin/env python3
"""Render the final Chinese research manuscript with selectable text and links.

PyMuPDF Story embeds its CJK fallback fonts and retains links. The Markdown
source is the editable document; this renderer only creates a reading copy.
"""
from __future__ import annotations
import argparse,html,json,re
from pathlib import Path
import fitz

ROOT=Path(__file__).resolve().parent

def inline(s):
    s=html.escape(s,quote=False)
    s=re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
    s=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',s)
    s=re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)',r'<a href="\2">\1</a>',s)
    # A readable link label avoids overflowing pages with encoded PDF URLs.
    s=re.sub(r'(?<!["(])(https?://[^\s；。<]+)',lambda m:f'<a href="{m[1]}">[在线来源]</a>',s)
    return s

def to_html(md,base_dir):
    lines=md.splitlines();out=[];i=0
    while i<len(lines):
        line=lines[i]
        if not line.strip():i+=1;continue
        if line.startswith('```'):
            b=[];i+=1
            while i<len(lines) and not lines[i].startswith('```'):b.append(lines[i]);i+=1
            out.append('<pre>'+html.escape('\n'.join(b))+'</pre>');i+=1;continue
        if line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].startswith('|'):
                cells=[s.strip() for s in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r'[:\- ]+',s) for s in cells):rows.append(cells)
                i+=1
            out.append('<table>')
            for j,row in enumerate(rows):
                tag='th' if j==0 else 'td'
                out.append('<tr>'+''.join(f'<{tag}>{inline(c)}</{tag}>' for c in row)+'</tr>')
            out.append('</table>');continue
        m=re.match(r'!\[([^\]]*)\]\(([^)]+)\)',line)
        if m:
            image_path=Path(m[2]);image_path=image_path if image_path.is_absolute() else (base_dir/image_path).resolve()
            if not image_path.exists():raise FileNotFoundError(image_path)
            out.append(f'<div class="figure"><img src="{image_path}" width="460"/><p class="caption">{inline(m[1])}</p></div>');i+=1;continue
        m=re.match(r'^(#{1,6}) (.+)',line)
        if m:
            n=len(m[1]);out.append(f'<h{n}>{inline(m[2])}</h{n}>');i+=1;continue
        if re.match(r'^[-*] ',line):
            out.append('<ul>')
            while i<len(lines) and re.match(r'^[-*] ',lines[i]):out.append('<li>'+inline(lines[i][2:])+'</li>');i+=1
            out.append('</ul>');continue
        b=[line];i+=1
        while i<len(lines) and lines[i].strip() and not re.match(r'^(#|\||```|!\[|[-*] )',lines[i]):b.append(lines[i]);i+=1
        out.append('<p>'+inline(' '.join(b))+'</p>')
    return '\n'.join(out)

def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    md=a.source.read_text()
    if re.search(r'\{\{[A-Z_]+\}\}',md):raise SystemExit('Refusing unresolved manuscript placeholders')
    body=md.split('## 参考资料')[0]
    han=len(re.findall(r'[\u4e00-\u9fff]',body))
    if han<6000:raise SystemExit('Course report body has fewer than 6000 Chinese characters')
    content=to_html(md,a.source.resolve().parent)
    css='''
    body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.65; color:#162b3f; }
    h1 {font-size:25pt;line-height:1.3;margin:0 0 18pt 0;color:#142d46;}
    h2 {font-size:16pt;line-height:1.4;margin-top:22pt;margin-bottom:10pt;color:#142d46;}
    h3 {font-size:12pt;line-height:1.5;margin-top:15pt;margin-bottom:6pt;color:#2369a8;}
    p {margin:0 0 10pt 0;text-align:justify;}
    a {color:#2369a8;text-decoration:none;}
    table {border-collapse:collapse; width:100%; margin:12pt 0 14pt 0;font-size:9pt;}
    th {background-color:#142d46;color:white;font-weight:bold;text-align:left;}
    th,td {padding:7pt 6pt;border-bottom:1px solid #dbe3ea;vertical-align:top;}
    code {font-family:monospace;font-size:9pt;}
    pre {font-family:monospace;font-size:8pt;line-height:1.4;background-color:#edf3f8;padding:8pt;white-space:pre-wrap;}
    .caption {font-size:9pt;color:#536779;text-align:left;margin-bottom:12pt;}
    .figure {margin:14pt 0;}
    '''
    a.output.parent.mkdir(exist_ok=True,parents=True)
    html_path=a.output.with_suffix('.html');html_path.write_text('<!doctype html><html><head><meta charset="utf-8"><style>'+css+'</style></head><body>'+content+'</body></html>')
    story=fitz.Story(html=content,user_css=css,archive=fitz.Archive('/'))
    media=fitz.Rect(0,0,595.276,841.89);region=fitz.Rect(57,56,538,785)
    doc=story.write_with_links(lambda rect_num,filled:(media,region,None))
    for i,page in enumerate(doc):
        page.insert_text((57,820),'Steam review research | 2026-12-09',fontsize=8,fontname='helv',color=(.33,.4,.47))
        page.insert_text((502,820),f'{i+1} / {len(doc)}',fontsize=8,fontname='helv',color=(.33,.4,.47))
    doc.set_metadata({'title':'表面好评率会骗人吗？——Steam 首周行为与长尾销售预测','subject':'经济金融机器学习课程研究报告','author':'Research project with disclosed AI assistance','keywords':'Steam, interval regression, reviews, sales'})
    doc.save(a.output,garbage=4,deflate=True)
    proof=a.output.parent/'report_rendered_pages';proof.mkdir(exist_ok=True)
    for i,page in enumerate(doc):page.get_pixmap(matrix=fitz.Matrix(1.3,1.3)).save(proof/f'page-{i+1:02}.png')
    receipt={'source':str(a.source),'output':str(a.output),'body_chinese_characters':han,'pages':len(doc),'text_extract_characters':sum(len(p.get_text()) for p in doc),'rendered_all_pages':True}
    a.output.with_suffix('.render.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2));print(json.dumps(receipt,ensure_ascii=False))

if __name__=='__main__':main()
