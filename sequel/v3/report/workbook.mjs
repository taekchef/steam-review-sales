import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
const root=process.argv[2];
const target=path.join(root,'outputs','group11-sequel-v3');
const [rows,charts,tables]=JSON.parse(await fs.readFile(path.join(root,'.cache','exhibits.json'),'utf8'));
const wb=Workbook.create();
const dark='#123946',teal='#126D70',grey='#526771',white='#FFFFFF',bold='#DBEFEB';
const face='Noto Sans CJK SC';
const band=(s,i,n,t,fill,color,sz=11,h=32,b=true)=>{
 const r=s.getRangeByIndexes(i-1,0,1,n);
 r.merge(); r.values=[[t]];
 r.format={fill,font:{name:face,color,bold:b,size:sz},rowHeightPx:h,verticalAlignment:'center',horizontalAlignment:'left'};
};
function sheet(name,sizes,title,description,tab){
 const s=wb.worksheets.add(name);
 s.showGridLines=false; s.tabColor=tab;
 sizes.forEach((w,j)=>{s.getCell(0,j).format.columnWidthPx=w});
 s.getCell(0,0).format.rowHeightPx=11;
 band(s,2,sizes.length,title,white,dark,16,41);
 s.getRangeByIndexes(1,0,1,sizes.length).format.borders={bottom:{style:'medium',color:teal}};
 band(s,3,sizes.length,description,white,grey,10,34,false);
 s.freezePanes.freezeRows(3);
 return s;
}
function grid(s,n,val,ht=32){
 const k=val[0].length;
 const cells=s.getRangeByIndexes(n-1,0,val.length,k);
 cells.values=val;
 cells.format={font:{name:face,color:dark,size:11},verticalAlignment:'center',wrapText:true,rowHeightPx:ht};
 for(let i=1;i<val.length;i+=2)s.getRangeByIndexes(n+i-1,0,1,k).format.fill='#F0F6F7';
 const title=s.getRangeByIndexes(n-1,0,1,k);
 title.format={fill:dark,font:{name:face,size:10,bold:true,color:white},verticalAlignment:'center',wrapText:true,rowHeightPx:36};
}
const a=sheet('命中复核',[158,82,101,111,101,111,101,101,104],'系列信息多带来多少次正确选择','第 11 组　　早期为 2017 至 2020 年，后期从 2021 年起。两个目标都在同一批完整测试组上计分。',dark);
band(a,5,9,'来源　论文表 6，原档与更新档的 paired.csv。蓝色为测试计数，最后三列为公式，单位为百分点。',white,grey,10,33,false);
grid(a,6,[['月均档案与时期','组数','在线历史','在线加系列','估销历史','估销加系列','在线增益','估销增益','增益差'],...rows.map(r=>r.concat([null,null,null]))],38);
a.getRange('B7:F12').format.font={name:face,color:'#185A9A',size:11};
a.getRange('G7:I7').formulas=[['=(D7-C7)/$B7*100','=(F7-E7)/$B7*100','=G7-H7']];
a.getRange('G7:I12').fillDown();a.getRange('G7:I12').setNumberFormat('0.00');
a.getRange('I7:I12').format.fill=bold;
band(a,14,9,'如何复核',bold,dark);
band(a,15,9,'每一行先算在线与估销量各多命中多少次，分别除以组数。用前者减后者，得到最后一列。',white,grey,11,31,false);
band(a,16,9,'全期包括早期和后期。两份档案有重叠，跨档不能相加。成对排序和长期结果另见论文表 12、17。',white,grey,11,31,false);
band(a,17,9,'课件图表页提供可复制的数值，论文各表页保留正文精度。修改此表不会同步改动 Word 或 PowerPoint。',white,grey,11,31,false);
const c=sheet('课件图表',[330,240,218,220],'课堂展示的 18 张图','按 29 页课件顺序排列。比例以百分数显示，百分点以数值显示。所有数据取自可编辑图表。',teal);
const p=sheet('论文各表',[334,235,245,212,185],'论文的二十一张表','保留论文里的原始表述、区间和精度。表头上方列出可复查的文件，上版指第二版研究目录。',teal);
for(const [s,src,n] of [[c,charts,4],[p,tables,5]]){
 let i=5;
 for(const [title,ref,values] of src){
   band(s,i,n,title,bold,dark,12,35);
   band(s,i+1,n,'来源　'+ref,white,grey,10,28,false);
   grid(s,i+2,values,s===c?32:47);
   if(s===c){
     const page=Number(title.split(' ')[1]);
     const prec=[3,6,8,20,27,29].includes(page)?'0.0%':[16,25].includes(page)?'0.00%':
       [5,12,19].includes(page)?'#,##0': [17,18].includes(page)?'0.000':'0.00';
     const start=page===16?0:1;
     s.getRangeByIndexes(i+2,start,values.length-1,values[0].length-start).setNumberFormat(prec);
   }
   i+=values.length+3;
 }
}
wb.recalculate();
const expected=13/287*100;
if(Math.abs(a.getRange('I10').values[0][0]-expected)>1e-8)throw Error('Incorrect difference');
a.getRange('D10').values=[[168]];wb.recalculate();
if(Math.abs(a.getRange('I10').values[0][0]-14/287*100)>1e-8)throw Error('Recalculation failed');
a.getRange('D10').values=[[167]];wb.recalculate();
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME[?]|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:10}});
console.log(errors.ndjson,a.getRange('I10').values);
for(const [s,k,idx] of [[a,'A1:I17',1],[c,'A1:D21',2],[p,'A1:E22',3]]){
 const blob=await wb.render({sheetName:s.name,range:k,scale:.93,format:'png'});
 await fs.writeFile(path.join(root,'.cache','sheet'+idx+'.png'),new Uint8Array(await blob.arrayBuffer()));
}
await fs.mkdir(target,{recursive:true});
const product=await SpreadsheetFile.exportXlsx(wb);
const file='图表底数与核对V3.xlsx';
await product.save(path.join(target,file));
await fs.copyFile(path.join(target,file),path.join(root,'delivery',file));
