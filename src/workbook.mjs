// Workbook layout and formulas. Render with the Codex spreadsheet runtime.
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
const resolveRuntime=createRequire(import.meta.url);
const { Workbook, SpreadsheetFile }=await import(pathToFileURL(resolveRuntime.resolve('@oai/artifact-tool')).href);

const home=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const root=path.resolve(process.argv[2] || home);
const qa=process.env.PREVIEW_DIR;
const cfg=JSON.parse(await fs.readFile(path.join(root,'data/run.json'),'utf8'));
const map=JSON.parse(await fs.readFile(path.join(home,'config/mapping.json'),'utf8'));
const getRows=rel=>JSON.parse(execFileSync(process.env.PYTHON || 'python3',['-c',
 "import csv,json,sys;print(json.dumps(list(csv.DictReader(open(sys.argv[1],encoding='utf-8')))))",path.join(root,rel)],{maxBuffer:50000000}));
const rows=getRows('legacy/events.csv'), stores=getRows('data/stores.csv'), markets=getRows('data/markets.csv');
const marketNames=Object.fromEntries(markets.map(m=>[m.market_id,m.market_name]));
const file=path.join(root,'legacy/Retail_Events.xlsx');
const day=s=>new Date(s+'T00:00:00Z');
const money='"$"#,##0.00"  "', pct='0.0%"  "', date='mmm d, yy"  "', num='#,##0"  "';
const ink='#233B50', steel='#336B87', muted='#476277', sea='#E4EFF3', pale='#F2F2F2', red='#982F28';
const cols='ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').concat(['AA','AB','AC','AD']);
const body={name:'Helvetica Neue',size:10,color:ink};
const wb=Workbook.create();
const [p,f,w]=[map.sheet,'Fall Recap','Weekly Results'].map(name=>wb.worksheets.add(name));
const end=8+rows.length, last=10+stores.length;
let jan=day(cfg.year+'-01-01');
jan.setUTCDate(1-((jan.getUTCDay()+6)%7));
const weeks=Math.ceil((day((cfg.year+1)+'-01-01')-jan)/604800000);
const tail=10+weeks;
const range=(s,a)=>s.getRange(a), put=(s,a,v)=>range(s,a).values=[[v]];
const fx=(s,a,x)=>range(s,a).formulas=[['='+x]];
const str=(col)=>"'"+p.name+"'!$"+col+'$9:$'+col+'$'+end;
function band(s,a,color=sea) {
  const r=range(s,a);
  r.format.fill=color;r.format.font={...body,bold:true};r.format.rowHeight=14;
}
function note(s,a,msg){
  put(s,a,msg);range(s,a).format.font={...body,italic:true,color:muted};
}
function number(s,a,fmt){
  const r=range(s,a);r.setNumberFormat(fmt);r.format.horizontalAlignment='right';
}
function mark(s,row){
  put(s,'A'+row,'x'); range(s,'A'+row).format.font={...body,color:'#B5C7D3'};
}
function base(s,widths,n,title,freezeRows,freezeCols){
  const last=cols[widths.length];
  s.showGridLines=false;
  const all=range(s,'A2:'+last+n);
  all.format.font=body; all.format.rowHeight=14; all.format.verticalAlignment='center';
  range(s,'A1').format.columnWidth=2.83203125;
  widths.forEach((v,i)=>range(s,cols[i+1]+1).format.columnWidth=v);
  const t=range(s,'B2:'+last+'2');
  t.format.borders={bottom:{style:'thin',color:'#8EACBF'}};
  t.format.rowHeight=23;
  put(s,'B2',title);range(s,'B2').format.font={...body,bold:true,size:14};
  put(s,'B3',s.name);range(s,'B3').format.font={...body,color:steel,bold:true};
  range(s,'B4').format.rowHeight=6;
  range(s,'B7').format.rowHeight=6;
  s.freezePanes.freezeRows(freezeRows);s.freezePanes.freezeColumns(freezeCols);
}
function table(s,row,lastCol,n,headers,name){
  let header=range(s,'B'+row+':'+lastCol+row);
  header.values=[headers];
  const t=s.tables.add('B'+row+':'+lastCol+n,true,name);
  t.style='TableStyleLight9';t.showFilterButton=true;
  band(s,'B'+row+':'+lastCol+row,pale);
  header.format.horizontalAlignment='center';header.format.wrapText=true;header.format.rowHeight=32;
  header.format.borders={bottom:{style:'thin',color:'#A5BDC8'}};
  mark(s,row);
}
function warn(s,a,formula){
  range(s,a).conditionalFormats.addCustom(formula,{fill:'#FCE7E2',font:{color:red,bold:true}});
}
function block(s,a,formula,count,start){
  range(s,a).formulas=Array.from({length:count},(_,i)=>formula(start+i).map(x=>'='+x));
  range(s,a).format.font={...body,color:'#132B38'};
}
function convert(v,k){
  if(v==null || v==='')return null;
  return k==='date'?day(v):k==='text'?v:Number(v);
}

base(p,[19,16,28,16,23,25,20,23,14,16,16,25,13,20,29,20,19,18,18,18,20,17,19,40,14,15,16,14,20],end,
    'Retail event register for '+cfg.year+' (synthetic)',8,4);
range(p,'B9:AD'+end).values=rows.map(row=>map.fields.map(c=>convert(row[c.key],c.type)));
table(p,8,'AD',end,map.fields.map(c=>c.header),'EventRegister');
band(p,'B5:I5');mark(p,5);
put(p,'B5','Events');fx(p,'C5','COUNTA(B9:B'+end+')');
put(p,'D5','Completed');fx(p,'E5','COUNTIFS(E9:E'+end+',"Completed")');
put(p,'F5','Results missing');fx(p,'G5','COUNTIFS(AA9:AA'+end+',"Missing")');
put(p,'H5','Snapshot');put(p,'I5',day(cfg.as_of));number(p,'I5','mmm d, yyyy');
note(p,'B6','Synthetic data in USD. Goals include approved changes. Filter Result for missing reports. Reporting rules are provisional.');
note(p,'R6','Actual retailer assumes a contribution toward event spend. Weekly sales repeat for events at the same store in the same week.');
note(p,'Z6','Prototype fields support reporting. Fall sales split each store-week across filed fall events.');
for(const col of ['C','E','G']) {number(p,col+'5',num);range(p,col+'5').format.horizontalAlignment='center';}
block(p,'J9:J'+end,i=>['IF(COUNT(K'+i+':L'+i+')=2,L'+i+'-K'+i+'+1,"n.a.")'],rows.length,9);
block(p,'W9:W'+end,i=>['IF(AA'+i+'="Filed",IFERROR(V'+i+'/R'+i+',"n.a."),"n.a.")'],rows.length,9);
block(p,'AA9:AD'+end,i=>[
 'IF(E'+i+'="Completed",IF(COUNT(V'+i+')=1,"Filed","Missing"),"n.a.")',
 'IF(COUNT(C'+i+')=1,C'+i+'-WEEKDAY(C'+i+',2)+1,"n.a.")',
 'IF(AND(E'+i+'="Completed",C'+i+">='Fall Recap'!$C$5,C"+i+"<='Fall Recap'!$E$5),"+'"Yes","No")',
 'IF(AND(AC'+i+'="Yes",AA'+i+'="Filed"),X'+i+'/COUNTIFS($Z$9:$Z$'+end+',Z'+i+',$AB$9:$AB$'+end+',AB'+i+',$AC$9:$AC$'+end+',"Yes",$AA$9:$AA$'+end+',"Filed"),0)'
],rows.length,9);
for(const col of ['C','K','L','AB']) number(p,col+'9:'+col+end,date);
for(const col of ['R','S','T','U','V','X','AD']) number(p,col+'9:'+col+end,money);
number(p,'J9:J'+end,num);number(p,'W9:W'+end,pct);
for(const a of ['J9:J','W9:W','AA9:AD']) range(p,a+end).format.fill='#EFF5F7';
for(const a of ['R9:V','X9:X'])range(p,a+end).format.font.color='#154AA0';
const lists={E:['Completed','Planned','Cancelled'],H:cfg.markets,I:cfg.accounts,M:Object.keys(cfg.event_types),
  N:['Yes','No'],O:['New','Anniversary','Returning'],P:cfg.campaigns.flat(),Q:cfg.evite_statuses};
for(const [col,values] of Object.entries(lists)){
  if(values.join(',').length>250||values.some(v=>v.includes(',')))throw Error('Use shorter dropdown labels for '+col);
  range(p,col+'9:'+col+end).dataValidation={rule:{type:'list',values},errorAlert:{show:true,style:'stop',title:'Invalid selection',message:'Select a value from the dropdown.'}};
}
for(const col of ['R','S','T','U','V','X']){
  p.dataValidations.add({range:col+'9:'+col+end,ignoreBlanks:col!=='R',errorAlert:{show:true,style:'stop',title:'Check amount',message:col==='R'?'Enter a positive goal.':'Enter zero or a positive amount.'},rule:{type:'decimal',operator:col==='R'?'greaterThan':'greaterThanOrEqual',formula1:0}});
}
warn(p,'AA9:AA'+end,'AA9="Missing"');warn(p,'V9:V'+end,'$AA9="Missing"');
warn(p,'R9:R'+end,'OR(R9<=0,COUNT(R9)=0)');warn(p,'C9:C'+end,'OR(C9<>K9,L9<K9,COUNT(C9)=0)');
warn(p,'X9:X'+end,'AND(AA9="Filed",COUNT(X9)=0)');
range(p,'E9:E'+end).conditionalFormats.addCustom('E9="Cancelled"',{fill:'#EFEFF1',font:{color:'#676776'}});
range(p,'E9:E'+end).conditionalFormats.addCustom('E9="Planned"',{fill:'#FFF0D0',font:{color:'#795109'}});
console.log('Planner prepared',rows.length);

base(f,[15,27,19,15,14,13,20,19,19,17,19,16],last,'Fall performance by location (synthetic USD)',10,3);
base(w,[18,17,15,13,16,19,20,19,16,15,19,19],tail,'Weekly event results for '+cfg.year+' (synthetic USD)',10,2);
for (const s of [f,w]){
  band(s,'B8:M8');mark(s,8);mark(s,5);range(s,'B9').format.rowHeight=6;
  range(s,'B8:M8').format.borders={top:{style:'thin',color:steel}};
}
put(f,'B5','Fall starts');put(f,'C5',day(cfg.fall_start));put(f,'D5','Fall ends');put(f,'E5',day(cfg.fall_end));
put(f,'F5','Fall share');fx(f,'G5','IFERROR(E8/\'Weekly Results\'!D8,"n.a.")');number(f,'G5',pct);
note(f,'H5','Fall share uses all completed events in the year. Store shares use completed fall events.');
note(f,'B6','Provisional. Sales to date count each filed store-week once. Average attainment gives each filed event equal weight. Goals include missing results.');
for(const a of ['C5','E5']){
  number(f,a,'mmm d, yyyy');range(f,a).format.horizontalAlignment='center';range(f,a).format.fill='#FFF1CB';range(f,a).format.font.color='#164EAD';
  warn(f,a,'OR(COUNT($C$5,$E$5)<>2,$E$5<$C$5)');
}
put(f,'B8','Total');put(f,'C8','All locations');
range(f,'B11:D'+last).values=stores.map(s=>[s.store_id,s.location_name,marketNames[s.market_id]]);
table(f,10,'M',last,['Store ID','Location name','Market','Fall events','Share of fall','Filed','Sales to date','Fall goals','Event revenue','Avg. attainment','Filed goals','Weighted %'],'FallLocations');
const fallCriteria=i=>str('Z')+',$B'+i+','+str('AC')+',"Yes"';
const filed=','+str('AA')+',"Filed"';
block(f,'E11:M'+last,i=>{
 const group=fallCriteria(i);
 return ['COUNTIFS('+group+')','IFERROR(E'+i+'/$E$8,"n.a.")','COUNTIFS('+group+filed+')',
  'SUMIFS('+str('AD')+','+str('Z')+',$B'+i+')','SUMIFS('+str('R')+','+group+')',
  'SUMIFS('+str('V')+','+group+filed+')','IFERROR(SUMIFS('+str('W')+','+group+filed+')/G'+i+',"n.a.")',
  'SUMIFS('+str('R')+','+group+filed+')','IFERROR(J'+i+'/L'+i+',"n.a.")'];
},stores.length,11);
for(const col of ['E','F','G','H','I','J','L']) fx(f,col+'8','SUM('+col+'11:'+col+last+')');
fx(f,'K8','IFERROR(SUMIFS('+str('W')+','+str('AC')+',"Yes"'+filed+')/G8,"n.a.")');
fx(f,'M8','IFERROR(J8/L8,"n.a.")');
warn(f,'G11:G'+last,'$G11<$E11');
console.log('Fall prepared');
put(w,'B5','Fall differences');
put(w,'C5','Events');fx(w,'D5',"K8-'Fall Recap'!E8");
put(w,'E5','Goals');fx(w,'F5',"L8-'Fall Recap'!I8");
put(w,'G5','Revenue');fx(w,'H5',"ROUND(M8-'Fall Recap'!J8,2)");
note(w,'I5','All three differences should equal zero.');
for(const a of ['D5','F5','H5']){number(w,a,a==='D5'?num:money);range(w,a).format.horizontalAlignment='center';warn(w,a,a+'<>0');}
note(w,'B6','Provisional. Count completed events in the Monday week they start. Weighted % compares revenue with filed goals. Fall columns count only starts inside fall.');
put(w,'B8','Total');put(w,'C8','All weeks');
table(w,10,'M',tail,['Week of','Week ending','Completed','Filed','Missing','Total goal','Total actual revenue','Filed goals','Weighted %','Fall events','Fall goals','Fall revenue'],'WeekResults');
range(w,'B11:B'+tail).values=Array.from({length:weeks},(_,i)=>[new Date(jan.getTime()+i*604800000)]);
block(w,'C11:M'+tail,i=>{
  const by=str('AB')+',$B'+i, eligible=by+','+str('E')+',"Completed"', fall=by+','+str('AC')+',"Yes"';
  return ['B'+i+'+6','COUNTIFS('+eligible+')','COUNTIFS('+by+filed+')','D'+i+'-E'+i,
   'SUMIFS('+str('R')+','+eligible+')','SUMIFS('+str('V')+','+by+filed+')','SUMIFS('+str('R')+','+by+filed+')',
   'IFERROR(H'+i+'/I'+i+',"n.a.")','COUNTIFS('+fall+')','SUMIFS('+str('R')+','+fall+')','SUMIFS('+str('V')+','+fall+filed+')'];
},weeks,11);
for(const col of ['D','E','F','G','H','I','K','L','M'])fx(w,col+'8','SUM('+col+'11:'+col+tail+')');
fx(w,'J8','IFERROR(H8/I8,"n.a.")');
warn(w,'F11:F'+tail,'F11>0');
for(const [s,n,fmts] of [[f,last,[num,pct,num,money,money,money,pct,money,pct]],[w,tail,[num,num,num,money,money,money,pct,num,money,money]]]){
  fmts.forEach((fmt,i)=>{
    const col=cols[13-fmts.length+i];
    number(s,col+'8',fmt);number(s,col+'11:'+col+n,fmt);
  });
}
number(w,'B11:C'+tail,date);range(w,'K11:M'+tail).format.fill='#F0F6F8';
console.log('Recalculating');
wb.recalculate();
for(const s of [p,f,w]){
  const a=s===p?'B5:I5':'B8:M8';
  console.log((await wb.inspect({kind:'table',sheetId:s.name,range:a,include:'values,formulas',tableMaxRows:1,tableMaxCols:12,maxChars:1200})).ndjson);
}
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:10},maxChars:1000});
console.log('Error scan',errors.ndjson);
if(qa){
  await fs.mkdir(qa,{recursive:true});
  for(const [s,a,key] of [[p,'A1:J19','register'],[p,'R5:AD16','amounts'],[f,'A1:M24','fall'],[w,'A1:M24','week']]){
    const blob=await wb.render({sheetName:s.name,range:a,scale:1,format:'png'});
    await fs.writeFile(path.join(qa,key+'.png'),new Uint8Array(await blob.arrayBuffer()));
  }
}
const xlsx=await SpreadsheetFile.exportXlsx(wb);
await xlsx.save(file);
await fs.rm(file+'.inspect.ndjson',{force:true});
console.log('Saved',file);
