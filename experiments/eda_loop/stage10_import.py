import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
code="""
const out={};
out.openPcb=await eda.dmt_EditorControl.openDocument('5d19e5c5290954d1');
try{ out.import=await eda.pcb_Document.importChanges(undefined,true);}catch(e){out.importErr=String(e&&e.stack||e);}
const all=await eda.pcb_PrimitiveComponent.getAll();
out.comps=all.map(c=>({id:c.getState_PrimitiveId(),d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation(),l:c.getState_Layer()}));
try{ out.nets=await eda.pcb_Net.getAllNetsName(); }catch(e){out.netsErr=String(e);}
const v=await eda.pcb_Drc.check(true,false,true);
function leaves(x,acc){ if(Array.isArray(x)){x.forEach(i=>leaves(i,acc));}
 else if(x&&typeof x==='object'){ if(x.list) leaves(x.list,acc); else acc.push({name:x.name,rule:x.ruleName,type:x.errorType,obj:JSON.stringify(x.obj1||{}).slice(0,160)}); } return acc;}
const lf=Array.isArray(v)?leaves(v,[]):[];
out.drc={groups:Array.isArray(v)?v.length:v,leaves:lf.length,
 byRule:lf.reduce((a,x)=>{const k=x.rule||x.name||'?';a[k]=(a[k]||0)+1;return a;},{}),sample:lf.slice(0,6)};
out.save=await eda.pcb_Document.save();
return out;
"""
open('C:/Users/HK/proute-probe/loop10.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop10.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'importPcb','sec':round(time.time()-t,2),'rc':p.returncode,'stdout':p.stdout,'stderr':p.stderr[:500]}
open('C:/Users/HK/proute-probe/loop10_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop10',res['sec'])
