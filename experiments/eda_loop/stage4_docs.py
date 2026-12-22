import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='9aeb70a3-e5b9-4fd5-ae8d-11000743de54'
def run(args, timeout=120):
    t=time.time()
    p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
    return {'rc':p.returncode,'sec':round(time.time()-t,2),'stdout':p.stdout,'stderr':p.stderr[:500]}
def inv(name,code,timeout_ms=90000):
    r=run(['invoke','--session',SID,'--code',code,'--timeout',str(timeout_ms)],timeout=timeout_ms/1000+30)
    r['name']=name; return r
res=[]
res.append(inv('createSchematic','return await eda.dmt_Schematic.createSchematic();'))
res.append(inv('waitReady','return await eda.dmt_Project.waitForReady();'))
res.append(inv('currentInfo','return await eda.dmt_Project.getCurrentProjectInfo();'))
res.append(inv('boards','return await eda.dmt_Board.getAllBoardsInfo();'))
open('C:/Users/HK/proute-probe/loop4_out.json','w',encoding='utf-8').write(json.dumps({'sid':SID,'res':res},ensure_ascii=False,indent=2))
print('done loop4')
