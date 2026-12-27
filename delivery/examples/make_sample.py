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
    # 按官方 eprj3 文件夹工程格式 (easyeda/easyeda-eprj3-format 示例):
    # 清单 sample.eprj3 含 profile.boards/pcbs, PCB 文件 pcb/PCB1.epcb2,
    # 记录 shell||payload| , DOCHEAD 分段 (FOOTPRINT 在前, PCB 在后),
    # COMPONENT x/y/angle, ATTR Footprint 关联封装段 uuid,
    # PAD_NET shell id 为 JSON 数组字符串, 板框 POLY layerId=11 path 命令式。
    # 旧版清单只有 {"title":"sample"} 且 PCB 文件名 sample.epcb2,
    # 2026-12-27 真实 EDA 打开灰屏, 故重写。
    import hashlib
    def u(name): return hashlib.md5(("proute-sample-" + name).encode()).hexdigest()[:16]
    board_u, pcb_u, fp_u = u("board"), u("pcb"), u("soic8")
    os.makedirs(os.path.join(root, "pcb"), exist_ok=True)
    manifest = {
        "name": "sample", "owner_uuid": "", "creator_uuid": "",
        "created_at": "2026-12-27 00:00:00", "updated_at": "2026-12-27 00:00:00",
        "modifier_uuid": "", "content": "", "archive": False, "cbb_project": 0,
        "thumb": "", "ticket": 1, "g_ticket": 1, "boards": [],
        "block_symbol_attrs_groups": {}, "default_sheet": "", "branch_uuid": "",
        "pcb_count": 1, "format": "folder",
        "profile": {
            "boards": {board_u: {"uuid": board_u, "title": "Board1", "zIndex": 1}},
            "schematics": {}, "sheets": {},
            "pcbs": {pcb_u: {"uuid": pcb_u, "title": "PCB1", "board": board_u,
                             "parent_uuid": "", "source": "",
                             "version": "1", "updateTime": 1}},
            "panels": {}, "blockSymbols": {}, "owner": {"uuid": ""},
            "simSchematics": {}, "simulations": {},
        },
        "config": {"defaultSheet": "", "settings": {}},
    }
    open(os.path.join(root, "sample.eprj3"), "w").write(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    lines = []
    def rec(t, i, payload):
        lines.append(json.dumps({"type": t, "id": i, "ticket": 1}) + "||"
                     + json.dumps(payload) + "|")
    rec("DOCHEAD", fp_u, {"docType": "FOOTPRINT", "uuid": fp_u, "title": "SOIC8"})
    for j, (px, py) in enumerate(pads):
        rec("PAD", f"e{j+1}", {"num": str(j + 1), "centerX": px / 25.4,
                               "centerY": py / 25.4, "layerId": 1})
    rec("DOCHEAD", pcb_u, {"docType": "PCB", "uuid": pcb_u, "title": "PCB1"})
    for lid, lt in [(1, "TOP"), (2, "BOTTOM"), (11, "BOARD_OUTLINE")]:
        rec("LAYER", f"layer{lid}", {"layerId": lid, "layerType": lt})
    rec("POLY", "outline", {"layerId": 11,
        "path": ["R", 0, H / 25.4, W / 25.4, H / 25.4, 0, 0]})
    for ref, x, y, ang in comps:
        rec("COMPONENT", ref, {"x": x / 25.4, "y": y / 25.4, "angle": ang, "layerId": 1})
        rec("ATTR", f"attr-{ref}-fp", {"parentId": ref, "key": "Footprint", "value": fp_u})
        rec("ATTR", f"attr-{ref}-des", {"parentId": ref, "key": "Designator", "value": ref})
    for net, members in nets.items():
        for ref, pin in members:
            rec("PAD_NET", json.dumps(["PAD_NET", ref, pin, f"e{pin}"]),
                {"padNet": net})
    open(os.path.join(root, "pcb", "PCB1.epcb2"), "w").write("\n".join(lines) + "\n")
    stale = os.path.join(root, "pcb", "sample.epcb2")
    if os.path.exists(stale):
        os.remove(stale)  # 旧灰屏样本, 与 PCB1 并存会让解析选错文件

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
