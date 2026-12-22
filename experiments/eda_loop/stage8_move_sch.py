import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
PID='b4c3319ccce59a46106c6744cdbb6a07edcadf139d468a8bd5a04e53d3f6369a'
ids={"U1":"9bdab678b152c9a1","U2":"e7848e9459fad73f","Q1":"a1b3560dc65ad95c","Q2":"db356c863bf5ed2a","R1":"7e296bf21816d8c1","R2":"240232edd79d16fd","R3":"61797dd88586c54b","R4":"6885c214e2f16490","R5":"b025d42510d12789","R6":"63317dbd5d9170e7","R7":"451f9a6992e3277f","R8":"aaae7b20e70d0df0","R9":"9fabc41e65e7ead6","R10":"69c989617b75d070","R11":"676442dfdc670338","R12":"cdb631722cd85e7e","C1":"543cddf84075525e","C2":"90eb47a776154bec","C3":"f0d29e92b101e42f","C4":"32fe6adcf942ab12","C5":"dcec4256ede4653e","C6":"583a7ed58613aecc","C7":"a082e5517d025211","C8":"712f00482c402870"}
refs=list(ids.keys())
items=[{'ref':r,'id':ids[r],'x':120+(i%6)*170,'y':650-(i//6)*170} for i,r in enumerate(refs)]
code="""
const items=%s,pid='%s';
const out={upd:[],pins:{}};
for(const it of items){
  out.upd.push({ref:it.ref,r:await eda.sch_SourcePrimitiveComponent.update({projectId:pid,schematicName:'Schematic1',pageName:'P1',primitiveId:it.id,x:it.x,y:it.y})});
}
out.persist=await eda.sch_SourceDocument.waitForPersistReady({projectId:pid});
for(const it of items){
  const g=await eda.sch_SourcePrimitiveComponent.get({projectId:pid,schematicName:'Schematic1',pageName:'P1',designator:it.ref});
  out.pins[it.ref]=(g.value&&g.value.pins)||null;
}
out.openDoc=await eda.dmt_EditorControl.openDocument('4e2c65a6f399f3e8');
const v=await eda.sch_Drc.check(true,false,true);
out.drc={n:Array.isArray(v)?v.length:v,rules:Array.isArray(v)?v.reduce((a,x)=>{const k=(x&&x.rule)||(x&&x.ruleName)||'?';a[k]=(a[k]||0)+1;return a;},{}):null,
 sample:Array.isArray(v)?v.slice(0,3).map(x=>JSON.stringify(x).slice(0,300)):null};
out.save=await eda.sch_Document.save();
return out;
"""%(json.dumps(items),PID)
open('C:/Users/HK/proute-probe/loop8.js','w',encoding='utf-8').write(code)
t=time.time()
p=subprocess.run([EXE,'invoke','--session',SID,'--code-file','C:/Users/HK/proute-probe/loop8.js','--timeout','120000'],capture_output=True,text=True,timeout=150,encoding='utf-8',errors='replace')
res={'name':'moveSch24','sec':round(time.time()-t,2),'rc':p.returncode,'stdout':p.stdout,'stderr':p.stderr[:500],'items':items}
open('C:/Users/HK/proute-probe/loop8_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop8',res['sec'])
