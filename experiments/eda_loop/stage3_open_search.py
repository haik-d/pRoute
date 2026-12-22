import subprocess, json, time, os
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
OLD='8af11f54-42aa-4752-9f12-fc405375a591'
NAME='pRoute-eda-loop-1797900826'
UUID='b4c3319ccce59a46106c6744cdbb6a07edcadf139d468a8bd5a04e53d3f6369a'
def run(args, timeout=90):
    t=time.time()
    p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
    return {'args':args[:4],'rc':p.returncode,'sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]}
def inv(sid,name,code,timeout_ms=90000):
    r=run(['invoke','--session',sid,'--code',code,'--timeout',str(timeout_ms)],timeout=timeout_ms/1000+30)
    r['name']=name; return r
res=[]
base='C:/Users/HK/Documents/LCEDA-Pro/projects/'+NAME
res.append({'name':'ls','files':os.listdir(base) if os.path.isdir(base) else None})
res.append(run(['session','close','--session',OLD,'--destroy']))
path=base+'/'+NAME+'.eprj3'
r=run(['open','--path',path,'--headless','true']); res.append(r)
sid=json.loads(r['stdout'])['value']['sessionId']
res.append(inv(sid,'openProject',"return await eda.dmt_Project.openProject('%s');"%UUID))
res.append(inv(sid,'waitReady','return await eda.dmt_Project.waitForReady();'))
res.append(inv(sid,'currentInfo','return await eda.dmt_Project.getCurrentProjectInfo();'))
terms=['0603WAF1002T5E','CL10B104KB8NNNC','NE555DR','AMS1117-3.3','2N7002','LED 0603 red','Header-Male-2.54_1x4','SS14','0603WAF1001T5E','CC0603KRX7R9BB104']
code="""const terms=%s; const out=[];
const sleep=ms=>new Promise(r=>eda.sys_Timer.setTimeoutTimer('s'+Math.random(),ms,r));
for (const t of terms){
  let last=null;
  for(let k=0;k<6;k++){
    try{
      const d=await eda.lib_Device.search(t,undefined,undefined,undefined,5,1);
      last={term:t,n:d.length,items:d.map(x=>({name:x.name,uuid:x.uuid,supplier:x.otherProperty&&x.otherProperty['Supplier Part'],footprint:x.otherProperty&&x.otherProperty['Footprint']}))};
      break;
    }catch(e){ last={term:t,error:String(e)}; await sleep(1500); }
  }
  out.push(last);
}
return {sysLib:await eda.lib_LibrariesList.getSystemLibraryUuid(),out};""" % json.dumps(terms)
res.append(inv(sid,'deviceSearch',code,180000))
open('C:/Users/HK/proute-probe/loop3_out.json','w',encoding='utf-8').write(json.dumps({'sid':sid,'projectName':NAME,'projectUuid':UUID,'res':res},ensure_ascii=False,indent=2))
print('done loop3',sid)
