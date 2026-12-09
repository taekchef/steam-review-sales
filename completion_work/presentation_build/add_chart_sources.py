#!/usr/bin/env python3
"""Author source notes in the editable workbooks exported with our new charts.

Reads relationships without altering chart XML or chart formulas. Preserves the
Artifact Tool export and writes a separate candidate for package validation.
"""
import argparse,copy,io,json,posixpath,zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
import openpyxl
from openpyxl.styles import Alignment

p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('dest');p.add_argument('notes');a=p.parse_args()
notes=json.loads(Path(a.notes).read_text());updates={};receipts=[]
with zipfile.ZipFile(a.source) as z:
 for chart,source in notes.items():
  if chart not in z.namelist():raise ValueError(f'Chart path not in authored package: {chart}')
  ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
  root=ET.fromstring(z.read(chart));external=root.find('c:externalData',ns)
  if external is None:raise ValueError(f'No embedded workbook on {chart}')
  rid=external.get('{'+ns['r']+'}id')
  relpart=posixpath.join(posixpath.dirname(chart),'_rels',posixpath.basename(chart)+'.rels')
  rels=ET.fromstring(z.read(relpart));matching=[r for r in rels if r.get('Id')==rid]
  if len(matching)!=1:raise ValueError('Ambiguous workbook relationship')
  rel=matching[0]
  if rel.get('TargetMode')=='External':raise ValueError('External chart workbook not supported for this standalone deck')
  target=posixpath.normpath(posixpath.join(posixpath.dirname(chart),rel.get('Target'))).lstrip('/')
  wb=openpyxl.load_workbook(io.BytesIO(z.read(target)),data_only=False)
  ws=wb.active;data_rows=ws.max_row;data_columns=ws.max_column
  source_row=data_rows+2;ws.cell(source_row,1,'Source');ws.cell(source_row,2,source)
  for row in ws:
   for cell in row:
    if cell.value is not None:
     f=copy.copy(cell.font);f.name='Noto Sans CJK SC';f.sz=12;cell.font=f
  ws.column_dimensions['A'].width=40
  for col in range(2,max(3,data_columns+1)):
   ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width=24
  ws.cell(source_row,2).alignment=Alignment(wrap_text=True,vertical='top');ws.row_dimensions[source_row].height=75
  out=io.BytesIO();wb.save(out);updates[target]=out.getvalue()
  receipts.append({'chart_part':chart,'workbook_part':target,'source_row':source_row,'data_rows':data_rows,'data_columns':data_columns,'source':source})
 with zipfile.ZipFile(a.dest,'w',zipfile.ZIP_DEFLATED) as out:
  for entry in z.infolist():out.writestr(entry,updates.get(entry.filename,z.read(entry.filename)))
Path(a.dest+'.source_notes.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2))
print(json.dumps({'authored_workbooks':len(updates),'output':a.dest},ensure_ascii=False))
