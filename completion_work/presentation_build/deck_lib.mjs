import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import {execFileSync} from 'node:child_process';
import { Presentation, PresentationFile, FileBlob } from '@oai/artifact-tool';

export const FONT='Noto Sans CJK SC';
export const C={ink:'#142D46',blue:'#2369A8',muted:'#536779',light:'#EDF3F8',gray:'#DBE3EA',warm:'#AC5D38',white:'#FFFFFF'};
const SKILL='/home/agent/.codex/skills/builtins/presentations';
const helper=await import(pathToFileURL(path.join(SKILL,'container_tools/artifact_tool_utils.mjs')).href);
export const notes=helper.makeSpeakerNotesParagraphs;
export function text(slide,name,value,x,y,w,h,size=20,color=C.ink,bold=false){
  const t=slide.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{style:'solid',fill:'none',width:0}});
  t.text=value;t.text.style={typeface:FONT,fontSize:`${size}pt`,color,bold,alignment:'left',verticalAlignment:'top',autoFit:'none',wrap:'square',insets:0};return t;
}
export function box(slide,name,x,y,w,h,fill=C.light){
 return slide.shapes.add({name,geometry:'rect',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:'none',width:0}});
}
export function makeDeck(){
 const p=Presentation.create({slideSize:{width:1280,height:720}});
 p.theme.defaultFont=FONT;
 const master=p.masters.add('Research master');
 const body=p.layouts.add('Research body');body.setParentLayoutId(master.id);
 const title=body.placeholders.add({type:'title',index:0,geometry:'textbox',position:{left:72,top:50,width:1136,height:68}});
 title.text.style={typeface:FONT,fontSize:'28pt',bold:true,color:C.ink,insets:0,autoFit:'none',wrap:'square'};
 const subtitle=body.placeholders.add({type:'subtitle',index:1,geometry:'textbox',position:{left:72,top:126,width:1136,height:62}});
 subtitle.text.style={typeface:FONT,fontSize:'17pt',color:C.muted,insets:0,autoFit:'none',wrap:'square'};
 const cover=p.layouts.add('Research cover');cover.setParentLayoutId(master.id);
 const ct=cover.placeholders.add({type:'title',index:0,geometry:'textbox',position:{left:88,top:154,width:1110,height:90}});
 ct.text.style={typeface:FONT,fontSize:'40pt',bold:true,color:C.ink,insets:0,autoFit:'none'};
 const cs=cover.placeholders.add({type:'subtitle',index:1,geometry:'textbox',position:{left:90,top:281,width:1050,height:135}});
 cs.text.style={typeface:FONT,fontSize:'24pt',color:C.muted,insets:0,autoFit:'none',wrap:'square'};
 return {p,body,cover};
}
export function addSlide(deck,title,subtitle,source,cues=[]){
 const s=deck.p.slides.add();s.setLayout(deck.body);s.background.fill=C.white;
 s.placeholders.getItem('title').text=title;s.placeholders.getItem('subtitle').text=subtitle;
 text(s,'Source footnote',source,72,661,1030,25,10,C.muted);
 text(s,'Page number',String(deck.p.slides.items.length).padStart(2,'0'),1158,660,48,25,11,C.muted);
 s.speakerNotes.text=notes({cues,sources:[source]});return s;
}
export function table(slide,values,widths,{x=72,y=225,w=1136,h=365,size=18}={}){
 const t=slide.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,columnWidths:widths,values});
 t.borders.assign({style:'solid',fill:C.white,width:2});
 for(let r=0;r<values.length;r++) for(let c=0;c<values[0].length;c++){
  const cell=t.getCell(r,c);cell.fill=r===0?C.ink:(r%2?C.light:C.white);
  cell.text.style={typeface:FONT,fontSize:`${size}pt`,color:r===0?C.white:C.ink,bold:r===0,verticalAlignment:'middle',alignment:'left',wrap:'square',insets:{left:15,right:12,top:10,bottom:10},autoFit:'none'};
 }
 return t;
}
export function bars(slide,categories,series,{x=72,y=219,w=1136,h=391,min=0,max,numberFormat='0.00',legend=false,horizontal=false,size=15}={}){
 const tstyle={typeface:FONT,fontSize:`${size}pt`,fill:C.muted};
 // Author chart/workbook values with a common decimal precision. This keeps
 // their exact OOXML numeric contract stable across XLSX source-note saves;
 // full-precision scientific results remain in the delivered CSV/JSON files.
 const chartSeries=series.map(s=>({...s,values:s.values.map(v=>Number(Number(v).toPrecision(12)))}));
 return slide.charts.add('bar',{position:{left:x,top:y,width:w,height:h},categories,series:chartSeries,hasLegend:legend,
   legend:legend?{position:'bottom',textStyle:tstyle}:undefined,
   barOptions:{direction:horizontal?'bar':'column',grouping:'clustered',gapWidth:90},
   xAxis:{textStyle:tstyle,line:{style:'solid',fill:C.gray,width:1},numberFormatCode:horizontal?numberFormat:undefined},
   yAxis:{min,max,textStyle:tstyle,numberFormatCode:horizontal?undefined:numberFormat,majorGridlines:{style:'solid',fill:C.gray,width:1}},
   dataLabels:{showValue:true,position:'outEnd',numberFormatCode:numberFormat,textStyle:{typeface:FONT,fontSize:'14pt',fill:C.ink}},
   chartFill:C.white,plotAreaFill:C.white,chartLine:{style:'solid',fill:'none',width:0},plotAreaLine:{style:'solid',fill:'none',width:0}});
}
export async function saveDeck(deck,{workspaceDir,finalPath,stem='deck',tableSlides=[],chartSlides=[],chartSources={}}){
 const staging=path.join(workspaceDir,`.${stem}-build`);await fs.mkdir(staging,{recursive:true});
 const rawCandidate=path.join(staging,'candidate.pptx');
 await (await PresentationFile.exportPptx(deck.p)).save(rawCandidate);
 let candidate=rawCandidate;
 if(Object.keys(chartSources).length){
  const sourceFile=path.join(staging,'chart_sources.json');
  await fs.writeFile(sourceFile,JSON.stringify(chartSources,null,2));
  candidate=path.join(staging,'candidate_with_sources.pptx');
  execFileSync(process.env.CODEX_PRIMARY_RUNTIME_PYTHON,[path.join(workspaceDir,'presentation_build/add_chart_sources.py'),rawCandidate,candidate,sourceFile],{stdio:'inherit'});
 }
 const res=await helper.finalizePresentation({workspaceDir,candidatePath:candidate,finalPath,
  pythonExecutable:process.env.CODEX_PRIMARY_RUNTIME_PYTHON,
  integrityValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_package_integrity.py'),
  layoutValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_layout_geometry.py'),
  layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry',...tableSlides.flatMap(n=>['--require-native-table-slide',String(n)])],
  requiredNativeTableOwnerSlides:tableSlides,requiredNativeChartOwnerSlides:chartSlides,
  materializeLiteralChartWorkbooks:false,
  fontPolicy:{basis:'design',families:[FONT]},verifyArtifactToolImport:true,
  receiptPath:path.join(staging,'validation.json')});
 await fs.writeFile(path.join(staging,'finalizer_result.json'),JSON.stringify(res,null,2));
 const finalDeck=await PresentationFile.importPptx(await FileBlob.load(finalPath));
 if(finalDeck.slides.items.length!==deck.p.slides.items.length)throw Error('Final import changed slide count');
 for(let i=0;i<finalDeck.slides.items.length;i++){
  const s=finalDeck.slides.items[i];const name=`slide-${String(i+1).padStart(2,'0')}`;
  const png=await finalDeck.export({slide:s,format:'png',scale:1});
  await fs.writeFile(path.join(staging,`${name}.png`),new Uint8Array(await png.arrayBuffer()));
  const layout=await s.export({format:'layout',detail:'full'});await fs.writeFile(path.join(staging,`${name}.layout.json`),await layout.text());
 }
 await fs.writeFile(path.join(staging,'render_provenance.json'),JSON.stringify({renderedFromFinalPptx:true,finalPath,sha256:res.finalSha256,slides:finalDeck.slides.items.length,renderer:'Artifact Tool reimport of finalized PPTX; native PowerPoint not opened'},null,2));
 return {finalPath,staging,...res};
}
