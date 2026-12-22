import subprocess, json, time
EXE='D:/Program Files/lceda-pro/lceda-pro.exe'
def run(args):
    t=time.time(); p=subprocess.run([EXE]+args,capture_output=True,text=True,timeout=60,encoding='utf-8',errors='replace')
    return {'args':args,'sec':round(time.time()-t,2),'stdout':p.stdout[:7000]}
res=[]
for a in [['doc','api','--class-name','SCH_SourcePrimitiveComponent','--method-name','update'],
          ['doc','api','--class-name','SCH_SourcePrimitiveComponent','--method-name','remove'],
          ['doc','api','--search','ISCH_SourcePrimitiveWireAddOptions'],
          ['doc','api','--class-name','SCH_SourcePin','--method-name','getGeometry'],
          ['doc','api','--class-name','SCH_SourcePrimitiveAttribute','--method-name','addNetLabel']]:
    res.append(run(a))
open('C:/Users/HK/proute-probe/loop6_out.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=2))
print('done loop6')
