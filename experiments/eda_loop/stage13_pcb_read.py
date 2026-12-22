import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='5de7da95-fa5a-4659-8a12-5a73260a4e46'
code="""
const out={};
const tab=await eda.dmt_EditorControl.openDocument('5d19e5c5290954d1');
out.ready=await eda.dmt_EditorControl.waitForDocumentReady(tab);
out.actv=await eda.dmt_EditorControl.activateDocument(tab);
const all=await eda.pcb_PrimitiveComponent.getAll();
out.comps=all.map(c=>({id:c.getState_PrimitiveId(),d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation(),l:c.getState_Layer(),
 pads:(c.getState_Pads()||[]).map(p=>({n:p.getState_PadNumber?p.getState_PadNumber():p.padNumber,net:p.getState_Net?p.getState_Net():p.net,x:p.getState_X?p.getState_X():p.x,y:p.getState_Y?p.getState_Y():p.y}))}));
out.nets=await eda.pcb_Net.getAllNetsName();
const v=await eda.pcb_Drc.check(true,false,true);
function leaves(x,acc){ if(Array.isArray(x)){x.forEach(i=>leaves(i,acc));}
 else if(x&&typeof x==='object'){ if(x.list) leaves(x.list,acc); else acc.push({name:x.name,rule:x.ruleName,type:x.errorType,desc:x.description||x.desc||'',obj:JSON.stringify(x.obj1||{}).slice(0,200)}); } return acc;}
const lf=Array.isArray(v)?leaves(v,[]):[];
out.drc={groups:Array.isArray(v)?v.length:v,leaves:lf.length,byRule:lf.reduce((a,x)=>{const k=x.rule||x.name||'?';a[k]=(a[k]||0)+1;return a;},{}),sample:lf.slice(0,8)};
return out;
"""
open('C:/Users/HK/proute-probe/loop13.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop13.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'pcbRead','sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]}
open('C:/Users/HK/proute-probe/loop13_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop13',res['sec'])
