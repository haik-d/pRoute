import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
def run(args, timeout=60):
    t=time.time()
    try:
        p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=timeout,encoding='utf-8',errors='replace')
        return {'args':args,'rc':p.returncode,'sec':round(time.time()-t,2),'stdout':p.stdout[:9000],'stderr':p.stderr[:500]}
    except Exception as e:
        return {'args':args,'err':repr(e),'sec':round(time.time()-t,2)}
res=[]
res.append(run(['doctor']))
res.append(run(['session','list']))
res.append(run(['mode','query']))
for cls,m in [('DMT_Project','createProject'),('DMT_Project','getCurrentProjectInfo'),('PCB_PrimitiveComponent','modify'),('PCB_PrimitiveComponent','create'),('PCB_Document','importChanges'),('DMT_Pcb','createPcb'),('LIB_Device','search'),('LIB_Device','searchByProperties'),('SCH_SourcePrimitiveComponent','add'),('SCH_SourcePrimitiveWire','add'),('SCH_SourcePrimitiveComponent','addNetFlag'),('PCB_Drc','check')]:
    res.append(run(['doc','api','--class-name',cls,'--method-name',m]))
open('C:/Users/HK/proute-probe/loop1_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop1', len(res))
