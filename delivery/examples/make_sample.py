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
    # 2026-12-27 实机黑屏根因: 手写极简记录缺 CANVAS/META/NET 与完整字段,
    # EDA 画布渲染卡死。改法: PCB 主文档以官方空白模板
    # pcb_blank_template.epcb2 为底 (源自 easyeda/easyeda-eprj3-skill
    # templates/pcb.epcb2, MIT), 只改 DOCHEAD/META/板框并追加完整
    # NET/COMPONENT/ATTR/PAD_NET; FOOTPRINT/DEVICE 文档按官方格式
    # 字段表补全 (DOCHEAD 无 id, client/uuid 16 位小写十六进制,
    # CANVAS 必备, ticket 递增, id 16 位十六进制)。
    import hashlib
    def u(name): return hashlib.md5(("proute-sample-" + name).encode()).hexdigest()[:16]
    board_u, pcb_u, fp_u = u("board"), u("pcb"), u("soic8")
    dev_u, sym_u, client = u("device"), u("symbol"), u("client")
    ms = 1766793600000
    os.makedirs(os.path.join(root, "pcb"), exist_ok=True)
    manifest = {
        "name": "sample", "owner_uuid": u("owner") + u("owner2"),
        "creator_uuid": u("owner") + u("owner2"),
        "created_at": "2026-12-27 00:00:00", "updated_at": "2026-12-27 00:00:00",
        "modifier_uuid": u("owner") + u("owner2"), "content": "",
        "archive": False, "cbb_project": 0, "thumb": "", "ticket": 1,
        "g_ticket": 1, "boards": [], "block_symbol_attrs_groups": {},
        "default_sheet": "", "branch_uuid": "", "pcb_count": 1,
        "format": "folder",
        "profile": {
            "boards": {board_u: {"uuid": board_u, "title": "Board1", "zIndex": 1}},
            "schematics": {}, "sheets": {},
            "pcbs": {pcb_u: {"uuid": pcb_u, "title": "PCB1", "board": board_u,
                             "parent_uuid": "", "source": "",
                             "version": str(ms), "updateTime": ms}},
            "panels": {}, "blockSymbols": {},
            "owner": {"uuid": u("owner") + u("owner2")},
            "simSchematics": {}, "simulations": {},
        },
        "config": {"defaultSheet": "", "settings": {}},
    }
    open(os.path.join(root, "sample.eprj3"), "w").write(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    lines = []
    def rec(t, payload, rid=None, ticket=[0]):
        ticket[0] += 1
        shell = {"type": t}
        if rid is not None: shell["id"] = rid
        shell["ticket"] = ticket[0]
        if t == "DOCHEAD": shell = {"type": t}
        lines.append(json.dumps(shell) + "||" + json.dumps(payload) + "|")
        return ticket[0]
    def dochead(doc, uuid):
        rec("DOCHEAD", {"docType": doc, "client": client, "uuid": uuid,
                        "updateTime": ms, "version": str(ms),
                        "editVersion": "4.1.140", "user": {}})
    # ---- FOOTPRINT 文档 (SOIC8) ----
    dochead("FOOTPRINT", fp_u)
    rec("META", {"title": "SOIC8", "description": "pRoute synthetic sample",
                 "tags": [], "source": ""}, "META")
    fp_layers = [(1,"TOP","Top Layer","#FF0000","#7F0000"),(2,"BOTTOM","Bottom Layer","#0000FF","#00007F"),
        (3,"TOP_SILK","Top Silkscreen Layer","#FFCC00","#7F6600"),(4,"BOT_SILK","Bottom Silkscreen Layer","#66CC33","#336619"),
        (7,"TOP_PASTE_MASK","Top Paste Mask Layer","#808080","#404040"),(8,"BOT_PASTE_MASK","Bottom Paste Mask Layer","#800000","#400000"),
        (5,"TOP_SOLDER_MASK","Top Solder Mask Layer","#800080","#400040"),(6,"BOT_SOLDER_MASK","Bottom Solder Mask Layer","#AA00FF","#55007F"),
        (13,"DOCUMENT","Document Layer","#FFFFFF","#7F7F7F"),(11,"OUTLINE","Board Outline Layer","#FF00FF","#7F007F"),
        (12,"MULTI","Multi-Layer","#C0C0C0","#606060"),(9,"TOP_ASSEMBLY","Top Assembly Layer","#33CC99","#19664C"),
        (10,"BOT_ASSEMBLY","Bottom Assembly Layer","#5555FF","#2A2A7F"),(14,"MECHANICAL","Mechanical Layer","#F022F0","#781178"),
        (52,"COMPONENT_MODEL","Component Model Layer","#FFFFFF","#7F7F7F"),(48,"COMPONENT_SHAPE","Component Shape Layer","#00CCCC","#006666"),
        (51,"PIN_FLOATING","Pin Floating Layer","#FF99FF","#7F4C7F"),(49,"COMPONENT_MARKING","Component Marking Layer","#66FFCC","#337F66"),
        (50,"PIN_SOLDERING","Pin Soldering Layer","#CC9999","#664C4C")]
    for lid, lt, ln, ac, ic in fp_layers:
        rec("LAYER", {"layerType": lt, "layerName": ln, "use": True, "show": True,
                      "locked": False, "activeColor": ac, "activateTransparency": 1,
                      "inactiveColor": ic, "inactiveTransparency": 1},
            json.dumps(["LAYER", lid]))
    rec("ACTIVE_LAYER", {"layerId": 1}, "ACTIVE_LAYER")
    rec("CANVAS", {"originX": 0, "originY": 0, "unit": "mm", "gridXSize": 10,
                   "gridYSize": 10, "snapXSize": 0.5, "snapYSize": 0.5,
                   "gridType": "NONE", "multiGridType": "NONE",
                   "highlightValue": 0.5, "layerBrightness": "NORMAL"}, "CANVAS")
    rec("POLY", {"partitionId": "", "groupId": 0, "netName": "", "layerId": 48,
                 "width": 2, "locked": False, "zIndex": 1, "polyType": "NORMAL",
                 "path": [-98, 98, "L", 98, 98, 98, -98, -98, -98, -98, 98]},
        u("fp-outline"))
    pad_ids = {}
    for j, (px, py) in enumerate(pads):
        pid = u(f"pad{j+1}"); pad_ids[str(j+1)] = pid
        rec("PAD", {"partitionId": "", "groupId": 0, "netName": "", "layerId": 1,
                    "num": str(j+1), "centerX": px/25.4, "centerY": py/25.4,
                    "padAngle": 0, "hole": None,
                    "defaultPad": {"padType": "RECT", "width": 60, "height": 25, "radius": 0},
                    "specialPad": [], "padOffsetX": 0, "padOffsetY": 0,
                    "relativeAngle": 90, "plated": True, "padType": "NORMAL",
                    "topSolderExpansion": None, "bottomSolderExpansion": None,
                    "topPasteExpansion": None, "bottomPasteExpansion": None,
                    "locked": False, "zIndex": 2+j, "connectMode": None,
                    "spokeSpace": None, "spokeWidth": None, "spokeAngle": None,
                    "padLen": 0}, pid)
    for key, val in [("Footprint", "SOIC8"), ("Designator", "U?")]:
        rec("ATTR", {"partitionId": "", "groupId": 0, "parentId": "", "layerId": 3,
                     "x": None, "y": None, "key": key, "value": val,
                     "keyVisible": False, "valueVisible": False,
                     "fontFamily": "default", "fontSize": 67.5, "strokeWidth": 6,
                     "bold": False, "italic": False, "origin": "LEFT_BOTTOM",
                     "angle": 0, "reverse": False, "expansion": 0, "mirror": False,
                     "locked": False, "zIndex": 20}, u("fp-attr-"+key))
    rec("NET", {"netType": None, "specialColor": None, "retLine": True,
                "differentialName": None, "isPositiveNet": False,
                "equalLengthGroupName": None}, json.dumps(["NET", ""]))
    # ---- DEVICE 文档 ----
    dochead("DEVICE", dev_u)
    rec("META", {"title": "SOIC8", "tags": [], "source": "", "images": [],
                 "attributes": {"Symbol": sym_u, "Designator": "U?",
                                "Name": "SOIC8", "Description": "",
                                "Footprint": fp_u,
                                "FootprintName": json.dumps({"name": "SOIC8", "uuid": fp_u, "source": ""}),
                                "SymbolName": json.dumps({"name": "SOIC8", "uuid": sym_u, "source": ""})}},
        "META")
    # ---- PCB 主文档: 官方空白模板为底 ----
    here = os.path.dirname(os.path.abspath(__file__))
    tpl = open(os.path.join(here, "pcb_blank_template.epcb2")).read().splitlines()
    max_ticket = 0
    for line in tpl:
        if "||" not in line or line.rstrip().endswith("|||"): continue
        shell_s, payload_s = line.rstrip()[:-1].split("||", 1)
        shell, payload = json.loads(shell_s), json.loads(payload_s)
        max_ticket = max(max_ticket, shell.get("ticket", 0))
        if shell["type"] == "DOCHEAD":
            payload.update({"client": client, "uuid": pcb_u, "updateTime": ms,
                            "version": str(ms), "editVersion": "4.1.140"})
        elif shell["type"] == "META":
            payload.update({"title": "PCB1", "board": board_u})
        elif shell["type"] == "PREFERENCE":
            payload.setdefault("preferenceConfig", "{}")
        elif shell["type"] == "PRIMITIVE":
            # 模板自带 10 处与现行 schema 不符 (官方 validate-source 实测)
            if payload.get("color") is None and "color" in payload:
                payload["color"] = ""
            payload.setdefault("display", True)
        elif shell["type"] == "POLY" and payload.get("layerId") == 11:
            payload["path"] = ["R", 0, H/25.4, W/25.4, H/25.4, 0, 0]
            payload["polyType"] = "BOARD_OUTLINE"
        lines.append(json.dumps(shell) + "||" + json.dumps(payload) + "|")
    ticket = [max_ticket]
    def rec2(t, payload, rid):
        ticket[0] += 1
        lines.append(json.dumps({"type": t, "ticket": ticket[0], "id": rid})
                     + "||" + json.dumps(payload) + "|")
    # 网络记录 (PAD_NET 引用的每个网络都要有 NET, 含空网络)
    pin_net = {}
    for net, members in nets.items():
        for ref, pin in members: pin_net[(ref, pin)] = net
    for net in [""] + sorted(nets):
        rec2("NET", {"netType": None, "specialColor": None, "retLine": True,
                     "differentialName": None, "isPositiveNet": False,
                     "equalLengthGroupName": None}, json.dumps(["NET", net]))
    for ref, x, y, ang in comps:
        cid = u("comp-" + ref)
        pin_swap = {}
        for pin in [str(i) for i in range(1, 9)]:
            rec2("PAD_NET", {"partitionId": "", "padNet": pin_net.get((ref, pin), ""),
                             "padLen": None, "propagationDelay": None, "attrsMap": {}},
                 json.dumps(["PAD_NET", cid, pin, pad_ids[pin]]))
            pin_swap[cid + pad_ids[pin]] = {"pinClass": "", "differentialPairClass": ""}
        rec2("COMPONENT", {"partitionId": "", "groupId": 0, "layerId": 1,
                           "x": x/25.4, "y": y/25.4, "angle": ang,
                           "attrs": {"Reuse Block": "", "Group ID": "", "Channel ID": "",
                                     "Unique ID": u("uid-" + ref),
                                     "DeviceName": json.dumps({"name": "SOIC8", "source": "", "uuid": dev_u})},
                           "locked": False, "zIndex": -1, "pinSwap": False,
                           "pinSwapInfo": pin_swap, "footprintPrimitives": True}, cid)
        def attr(key, val, ax=None, ay=None, vis=False):
            rec2("ATTR", {"partitionId": "", "groupId": 0, "parentId": cid,
                          "layerId": 3, "x": ax, "y": ay, "key": key, "value": val,
                          "keyVisible": False, "valueVisible": vis,
                          "fontFamily": "default", "fontSize": 45, "strokeWidth": 6,
                          "bold": 0, "italic": 0, "origin": "LEFT_BOTTOM",
                          "angle": 90, "reverse": False, "expansion": 0,
                          "mirror": False, "locked": False, "zIndex": -1,
                          "specialColor": None}, u(f"attr-{ref}-{key}"))
        attr("Footprint", fp_u)
        attr("Designator", ref, x/25.4, y/25.4, True)
        attr("Device", dev_u)
    open(os.path.join(root, "pcb", "PCB1.epcb2"), "w").write("\n".join(lines) + "\n")
    stale = os.path.join(root, "pcb", "sample.epcb2")
    if os.path.exists(stale):
        os.remove(stale)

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
