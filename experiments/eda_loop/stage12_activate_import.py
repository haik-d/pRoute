import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='5de7da95-fa5a-4659-8a12-5a73260a4e46'
code="""
const out={};
async function act(uuid){ const tab=await eda.dmt_EditorControl.openDocument(uuid);
  let ready=null,actv=null;
  try{ready=await eda.dmt_EditorControl.waitForDocumentReady(tab);}catch(e){ready='err:'+String(e);}
  try{actv=await eda.dmt_EditorControl.activateDocument(tab);}catch(e){actv='err:'+String(e);}
  return {tab,ready,actv}; }
out.schAct=await act('4e2c65a6f399f3e8');
const all=await eda.sch_PrimitiveComponent.getAll();
out.schComps=all.map(c=>({d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y()}));
const v=await eda.sch_Drc.check(true,false,true);
out.schDrc={n:Array.isArray(v)?v.length:v,rules:Array.isArray(v)?v.reduce((a,x)=>{const k=(x&&x.rule)||'?';a[k]=(a[k]||0)+1;return a;},{}):null};
out.pcbAct=await act('5d19e5c5290954d1');
try{out.import=await eda.pcb_Document.importChanges(undefined,true);}catch(e){out.importErr=String(e&&e.stack||e);}
const pc=await eda.pcb_PrimitiveComponent.getAll();
out.pcbComps=pc.map(c=>({id:c.getState_PrimitiveId(),d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation(),l:c.getState_Layer()}));
try{out.nets=await eda.pcb_Net.getAllNetsName();}catch(e){out.netsErr=String(e);}
out.save=await eda.pcb_Document.save();
return out;
"""
open('C:/Users/HK/proute-probe/loop12.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop12.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'activateImport','sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]}
open('C:/Users/HK/proute-probe/loop12_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop12',res['sec'])
