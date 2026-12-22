import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
PID='b4c3319ccce59a46106c6744cdbb6a07edcadf139d468a8bd5a04e53d3f6369a'
SYS='0819f05c4eef4c71ace90d822a990e87'
comps=[('U1','NE555DR'),('U2','AMS1117-3.3'),('Q1','2N7002'),('Q2','2N7002')]
comps+=[('R%d'%i,'0603WAF1002T5E') for i in range(1,7)]
comps+=[('R%d'%i,'0603WAF1001T5E') for i in range(7,13)]
comps+=[('C%d'%i,'CL10B104KB8NNNC') for i in range(1,9)]
items=[]
for i,(ref,name) in enumerate(comps):
    items.append({'ref':ref,'name':name,'x':1500+(i%6)*1500,'y':6000-(i//6)*1500})
code="""
const items=%s, pid='%s', sys='%s';
const out={placed:[],gets:[]};
for(const it of items){
  const r=await eda.sch_SourcePrimitiveComponent.add({projectId:pid,schematicName:'Schematic1',pageName:'P1',libraryUuid:sys,name:it.name,x:it.x,y:it.y,designator:it.ref,rotation:0,mirror:false});
  out.placed.push({ref:it.ref,r});
}
out.persist=await eda.sch_SourceDocument.waitForPersistReady({projectId:pid});
for(const it of items){
  const g=await eda.sch_SourcePrimitiveComponent.get({projectId:pid,schematicName:'Schematic1',pageName:'P1',designator:it.ref});
  out.gets.push({ref:it.ref,g:JSON.stringify(g).slice(0,1200)});
}
out.openDoc=await eda.dmt_EditorControl.openDocument('4e2c65a6f399f3e8');
const all=await eda.sch_PrimitiveComponent.getAll();
out.canvas=all.map(c=>({d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation()}));
const v=await eda.sch_Drc.check(true,false,true);
out.drc={n:Array.isArray(v)?v.length:v,sample:Array.isArray(v)?v.slice(0,5).map(x=>JSON.stringify(x).slice(0,300)):null,
  rules:Array.isArray(v)?v.reduce((a,x)=>{const k=(x&&x.rule)||(x&&x.ruleName)||JSON.stringify(x).slice(0,60);a[k]=(a[k]||0)+1;return a;},{}):null};
out.save=await eda.sch_Document.save();
return out;
""" % (json.dumps(items),PID,SYS)
open('C:/Users/HK/proute-probe/loop5.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop5.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'placeSch24','sec':round(time.time()-t,2),'rc':p.returncode,'stdout':p.stdout,'stderr':p.stderr[:500],'items':items}
open('C:/Users/HK/proute-probe/loop5_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop5',res['sec'])
