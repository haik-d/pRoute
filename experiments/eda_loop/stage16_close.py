import subprocess, json, time, os
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
SID='5de7da95-fa5a-4659-8a12-5a73260a4e46'
def run(args):
    t=time.time(); p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=60,encoding='utf-8',errors='replace')
    return {'args':args[:4],'sec':round(time.time()-t,2),'stdout':p.stdout[:3000]}
res=[run(['session','close','--session',SID,'--destroy']),run(['session','list']),run(['doctor'])]
base='C:/Users/HK/Documents/LCEDA-Pro/projects/pRoute-eda-loop-1797900826'
files=[]
for root,dirs,fs in os.walk(base):
    for f in fs:
        p=os.path.join(root,f); files.append({'path':p.replace(base,''),'size':os.path.getsize(p)})
res.append({'files':files})
open('C:/Users/HK/proute-probe/loop16_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop16')
