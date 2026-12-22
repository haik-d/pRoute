import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
def run(args, timeout=90):
    t=time.time()
    p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
    return {'args':args[:4],'rc':p.returncode,'sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]}
def inv(sid,name,code,timeout_ms=60000):
    r=run(['invoke','--session',sid,'--code',code,'--timeout',str(timeout_ms)],timeout=timeout_ms/1000+30)
    r['name']=name
    return r
res=[]
r=run(['open','--headless','true']); res.append(r)
sid=json.loads(r['stdout'])['value']['sessionId']
name='pRoute-eda-loop-'+str(int(time.time()))
code=("return await eda.dmt_Project.createProject(%s,%s,undefined,undefined,'pRoute EDA loop demo (test project)','eprj3');"
      % (json.dumps(name), json.dumps(name)))
# createProject signature: (friendly, name, team, folder, description, collaborationMode, fileFormat)
code=("return await eda.dmt_Project.createProject(%s,%s,undefined,undefined,'pRoute EDA loop demo',undefined,'eprj3');"
      % (json.dumps(name), json.dumps(name)))
res.append(inv(sid,'createProject',code))
terms=['0603WAF1002T5E','CL10B104KB8NNNC','NE555DR','AMS1117-3.3','2N7002','LED 0603 red','Header-Male-2.54_1x4','SS14','0603WAF1001T5E','CC0603KRX7R9BB104']
js_terms=json.dumps(terms)
code2="""const terms=%s; const out=[];
for (const t of terms){
  try{
    const d=await eda.lib_Device.search(t,undefined,undefined,undefined,5,1);
    out.push({term:t,n:d.length,items:d.map(x=>({name:x.name,uuid:x.uuid,libraryUuid:x.libraryUuid,supplier:x.otherProperty&&x.otherProperty['Supplier Part'],footprint:x.otherProperty&&x.otherProperty['Footprint'],keys:Object.keys(x)}))});
  }catch(e){ out.push({term:t,error:String(e)}); }
}
return {sysLib:await eda.lib_LibrariesList.getSystemLibraryUuid(),out};""" % js_terms
res.append(inv(sid,'deviceSearch',code2,120000))
open('C:/Users/HK/proute-probe/loop2_out.json','w',encoding='utf-8').write(json.dumps({'sid':sid,'projectName':name,'res':res},ensure_ascii=False,indent=2))
print('done loop2',sid,name)
