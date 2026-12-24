"""构造合成样本: 同一布局写成 .eprj3 工程与 DSN 两份, 验证两条入口等价.
布局: 24 器件(8 脚 SOIC 式) 60x40mm 板, 网络随机连接(种子固定)."""
import json, math, os, random
rng=random.Random(20261225)
W,H=60000,40000  # um
comps=[]
for i in range(24):
    x=6000+(i%6)*9500+rng.uniform(-1500,1500); y=6000+(i//6)*9000+rng.uniform(-1500,1500)
    comps.append((f"U{i+1}",x,y,rng.choice([0,90,180,270])))
pads=[(-1900,-1270+i*635) for i in range(4)]+[(1900,-1270+i*635) for i in range(4)]  # um 局部
nets={}
for n in range(40):
    k=rng.randint(2,4); members=rng.sample(range(24),k)
    nets[f"NET{n}"]=[(comps[m][0],str(rng.randint(1,8))) for m in members]
nets["GND"]=[(c[0],"1") for c in comps[:12]]; nets["VCC"]=[(c[0],"8") for c in comps[12:]]

def write_eprj3(root):
    os.makedirs(os.path.join(root,"pcb"),exist_ok=True)
    open(os.path.join(root,"sample.eprj3"),"w").write(json.dumps({"title":"sample"})+"\n")
    lines=[]
    def rec(t,i,p): lines.append(json.dumps({"type":t,"id":i,"ticket":1})+"||"+json.dumps(p)+"|")
    rec("DOCHEAD","fp1",{"docType":"FOOTPRINT","title":"SOIC8"})
    for j,(px,py) in enumerate(pads):
        rec("PAD",f"pad{j+1}",{"num":str(j+1),"centerX":px/25.4,"centerY":py/25.4,"layerId":1})
    rec("DOCHEAD","pcb1",{"docType":"PCB","title":"sample"})
    rec("POLY","outline",{"layerId":11,"points":[[0,0],[W/25.4,0],[W/25.4,H/25.4],[0,H/25.4]]})
    for ref,x,y,ang in comps:
        rec("COMPONENT",ref,{"positionX":x/25.4,"positionY":y/25.4,"angle":ang,"layerId":1,"attrs":{}})
    for net,members in nets.items():
        for ref,pin in members:
            rec("PAD_NET",ref,{"padNum":pin,"padNet":net,"padId":f"pad{pin}"})
    open(os.path.join(root,"pcb","sample.epcb2"),"w").write("\n".join(lines)+"\n")

def write_dsn(path):
    L=["(pcb sample"," (parser)",
       " (resolution um 10)"," (unit um)",
       " (structure","  (layer F.Cu (type signal))","  (layer B.Cu (type signal))",
       f"  (boundary (path pcb 0 0 0 {W} 0 {W} {H} 0 {H} 0 0))"," )",
       " (library","  (image SOIC8"]
    for j,(px,py) in enumerate(pads):
        L.append(f"   (pin Pad {j+1} {px:.0f} {py:.0f})")
    L+=["   (outline (path signal 0 -2500 -2000 2500 -2000 2500 2000 -2500 2000 -2500 -2000))","  )"," )",
        " (placement","  (component SOIC8"]
    for ref,x,y,ang in comps:
        L.append(f"   (place {ref} {x:.0f} {y:.0f} front {ang})")
    L+=["  )"," )"," (network"]
    for net,members in nets.items():
        L.append(f"  (net {net} (pins "+" ".join(f"{r}-{p}" for r,p in members)+"))")
    L+=[" )",")"]
    open(path,"w").write("\n".join(L)+"\n")

if __name__=="__main__":
    here=os.path.dirname(os.path.abspath(__file__))
    write_eprj3(os.path.join(here,"sample.eprj3"))
    write_dsn(os.path.join(here,"sample.dsn"))
    print("sample.eprj3/ + sample.dsn 已生成")
