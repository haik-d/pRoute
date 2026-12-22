import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
OLD='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
NAME='pRoute-eda-loop-1797900826'
def run(args,timeout=120):
    t=time.time(); p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
    return {'args':args[:4],'sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:300]}
res=[]
res.append(run(['session','close','--session',OLD,'--destroy']))
r=run(['open','--path','C:/Users/HK/Documents/LCEDA-Pro/projects/'+NAME+'/'+NAME+'.eprj3','--headless','true']); res.append(r)
sid=json.loads(r['stdout'])['value']['sessionId']
code="""
const out={};
out.info=await eda.dmt_Project.getCurrentProjectInfo();
out.openSch=await eda.dmt_EditorControl.openDocument('4e2c65a6f399f3e8');
const all=await eda.sch_PrimitiveComponent.getAll();
out.schComps=all.map(c=>({d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y()}));
const v=await eda.sch_Drc.check(true,false,true);
out.schDrc={n:Array.isArray(v)?v.length:v,rules:Array.isArray(v)?v.reduce((a,x)=>{const k=(x&&x.rule)||'?';a[k]=(a[k]||0)+1;return a;},{}):null};
out.openPcb=await eda.dmt_EditorControl.openDocument('5d19e5c5290954d1');
try{out.import=await eda.pcb_Document.importChanges(undefined,true);}catch(e){out.importErr=String(e&&e.stack||e);}
const pc=await eda.pcb_PrimitiveComponent.getAll();
out.pcbComps=pc.map(c=>({id:c.getState_PrimitiveId(),d:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),r:c.getState_Rotation(),l:c.getState_Layer()}));
try{out.nets=await eda.pcb_Net.getAllNetsName();}catch(e){out.netsErr=String(e);}
return out;
"""
open('C:/Users/HK/proute-probe/loop11.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',sid,'--code-file','C:/Users/HK/proute-probe/loop11.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res.append({'name':'reopenCheck','sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]})
open('C:/Users/HK/proute-probe/loop11_out.json','w',encoding='utf-8').write(json.dumps({'sid':sid,'res':res},ensure_ascii=False,indent=2))
print('done loop11',sid)
