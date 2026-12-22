import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
PID='b4c3319ccce59a46106c6744cdbb6a07edcadf139d468a8bd5a04e53d3f6369a'
def run(args,timeout=90):
    t=time.time(); p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
    return {'args':args[:5],'sec':round(time.time()-t,2),'stdout':p.stdout[:6000],'stderr':p.stderr[:300]}
res=[]
res.append(run(['doc','api','--class-name','ISCH_SourcePrimitiveWireAddOptions']))
res.append(run(['doc','api','--class-name','ISCH_SourcePrimitiveComponentUpdateOptions']))
code="""
const pid='%s';
const out={};
out.upd1=await eda.sch_SourcePrimitiveComponent.update({projectId:pid,schematicName:'Schematic1',pageName:'P1',designator:'U1',x:150,y:600});
const g=await eda.sch_SourcePrimitiveComponent.get({projectId:pid,schematicName:'Schematic1',pageName:'P1',designator:'U1'});
out.getU1={x:g.value&&g.value.x,y:g.value&&g.value.y,pins:g.value&&g.value.pins,keys:g.value&&Object.keys(g.value)};
out.pinGeo=await eda.sch_SourcePin.getGeometry({projectId:pid,schematicName:'Schematic1',pageName:'P1',primitiveId:'9bdab678b152c9a1'});
return out;
"""%PID
open('C:/Users/HK/proute-probe/loop7.js','w',encoding='utf-8').write(code)
r=run(['invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop7.js','--timeout','60000']); r['name']='tryUpdate'; res.append(r)
open('C:/Users/HK/proute-probe/loop7_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop7')
