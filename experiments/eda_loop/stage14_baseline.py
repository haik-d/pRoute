
import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='5de7da95-fa5a-4659-8a12-5a73260a4e46'
items=[{"ref": "U1", "id": "efa1d2ead3213c67", "x": 196.9, "y": 984.3}, {"ref": "U2", "id": "250cbf783a7be2a8", "x": 590.6, "y": 984.3}, {"ref": "Q1", "id": "686bc8fb92b23b37", "x": 984.3, "y": 984.3}, {"ref": "Q2", "id": "9e9066b38427c2b2", "x": 1378.0, "y": 984.3}, {"ref": "R1", "id": "c14f16f03fa9e025", "x": 196.9, "y": 728.3}, {"ref": "R2", "id": "86d11df5c2ac1dce", "x": 590.6, "y": 728.3}, {"ref": "R3", "id": "7f9ad2868613d359", "x": 984.3, "y": 728.3}, {"ref": "R4", "id": "4406c44fed16bffe", "x": 1378.0, "y": 728.3}, {"ref": "R9", "id": "ea99ea3fe74a6dc8", "x": 196.9, "y": 472.4}, {"ref": "R10", "id": "f1aeb49bba4244b0", "x": 590.6, "y": 472.4}, {"ref": "R12", "id": "4acc22569e536a7b", "x": 984.3, "y": 472.4}, {"ref": "C1", "id": "bb3395153288a743", "x": 1378.0, "y": 472.4}, {"ref": "C2", "id": "8f2db22fbc87b04b", "x": 196.9, "y": 216.5}, {"ref": "C3", "id": "a5d82fb30c4274bc", "x": 590.6, "y": 216.5}, {"ref": "C4", "id": "dbce045869ec628f", "x": 984.3, "y": 216.5}, {"ref": "C5", "id": "da18dce9b55774f4", "x": 1378.0, "y": 216.5}, {"ref": "R5", "id": "404bdd2dadb35770", "x": 728.3, "y": 559.1}, {"ref": "R6", "id": "7fc937a936577963", "x": 788.2, "y": 559.1}, {"ref": "R7", "id": "cdc671e434cf65eb", "x": 848.0, "y": 559.1}, {"ref": "R8", "id": "a5870079a0ecd4b0", "x": 907.9, "y": 559.1}, {"ref": "R11", "id": "c615013fad3a0fa2", "x": 728.3, "y": 499.2}, {"ref": "C6", "id": "e49e632ce9e64a2c", "x": 788.2, "y": 499.2}, {"ref": "C7", "id": "b4e6c1ba8fe53ac4", "x": 848.0, "y": 499.2}, {"ref": "C8", "id": "c393ed6e9c366d82", "x": 907.9, "y": 499.2}]
code="""
const items=%s;
const out={moved:[]};
const tab=await eda.dmt_EditorControl.openDocument('5d19e5c5290954d1');
out.ready=await eda.dmt_EditorControl.waitForDocumentReady(tab);
out.actv=await eda.dmt_EditorControl.activateDocument(tab);
for(const it of items){
  await eda.pcb_PrimitiveComponent.modify(it.id,{x:it.x,y:it.y,rotation:0});
  const c=await eda.pcb_PrimitiveComponent.get(it.id);
  out.moved.push({ref:it.ref,x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation()});
}
const all=await eda.pcb_PrimitiveComponent.getAll();
out.comps=all.map(c=>({d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y()}));
const v=await eda.pcb_Drc.check(true,false,true);
function leaves(x,acc){ if(Array.isArray(x)){x.forEach(i=>leaves(i,acc));}
 else if(x&&typeof x==='object'){ if(x.list) leaves(x.list,acc); else acc.push({name:x.name,rule:x.ruleName,type:x.errorType,obj:JSON.stringify(x.obj1||{}).slice(0,160),obj2:JSON.stringify(x.obj2||{}).slice(0,160)}); } return acc;}
const lf=Array.isArray(v)?leaves(v,[]):[];
out.drc={groups:Array.isArray(v)?v.length:v,leaves:lf.length,byType:lf.reduce((a,x)=>{const k=x.type||x.rule||'?';a[k]=(a[k]||0)+1;return a;},{}),sample:lf.filter(x=>x.type!=='Connection Error').slice(0,10)};
out.save=await eda.pcb_Document.save();
return out;
"""%json.dumps(items)
open('C:/Users/HK/proute-probe/loop14.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop14.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'loop14','sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500],'items':items}
open('C:/Users/HK/proute-probe/loop14_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop14',res['sec'])
