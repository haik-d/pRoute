"""嘉立创EDA .eprj3 工程 -> board dict(与 struct_features.parse_board 同构, 单位 um).

格式依据官方文档(prodocs.lceda.cn format/pcb/component, format/primitives/pcb/pad,
api/guide/cli): .eprj3 为文件夹工程, PCB 在 pcb/*.epcb2; 每行一条记录
{"type":..,"id":..,"ticket":..}||{载荷}| ; COMPONENT 载荷 positionX/positionY
(或 x/y, mil), angle, layerId(1=顶层); PAD 载荷 num/centerX/centerY(mil);
PAD_NET 载荷 padNum/padNet/padId, shell id 为父 COMPONENT id, padId 对应
FOOTPRINT 文档内 PAD 行 id; 板框 POLY layerId=11。
兼容旧数组行 ["COMPONENT", id, ...] 与纯 JSON 行。只读解析, 不写工程。
未在真实编辑器导出的工程上验证过字段全集, 解析失败时调用方回退并明标。
"""
import json, math, os

MIL = 25.4  # mil -> um

def _records(path):
    for line in open(path, errors="ignore"):
        line = line.strip().rstrip("|").strip()
        if not line:
            continue
        shell, payload = {}, {}
        try:
            if "||" in line:
                a, b = line.split("||", 1)
                shell = json.loads(a); payload = json.loads(b) if b.strip() else {}
            else:
                obj = json.loads(line)
                if isinstance(obj, list):  # 旧数组行
                    shell = {"type": obj[0], "id": obj[1] if len(obj) > 1 else None}
                    payload = {"_array": obj}
                elif isinstance(obj, dict):
                    shell = obj; payload = obj
        except (ValueError, IndexError):
            continue
        if isinstance(payload, dict):
            yield shell, payload

def _num(d, *names):
    for n in names:
        v = d.get(n)
        if isinstance(v, (int, float)):
            return float(v)
    return None

def parse_epcb2(path):
    comps, pad_local, pad_nets, outline, layers = {}, {}, [], [], 2
    seg = 0; seg_pads = {}
    for shell, p in _records(path):
        t, sid = shell.get("type"), shell.get("id")
        if t == "DOCHEAD":
            seg += 1; continue
        if t == "COMPONENT":
            x = _num(p, "positionX", "x"); y = _num(p, "positionY", "y")
            if x is None and "_array" in p and len(p["_array"]) >= 6:
                a = p["_array"]; x, y = float(a[4]), float(a[5])
            if x is not None:
                comps[str(sid)] = dict(x=x * MIL, y=y * MIL,
                    angle=_num(p, "angle", "rotation") or 0.0,
                    layer=int(_num(p, "layerId", "layer") or 1))
        elif t == "PAD":
            cx = _num(p, "centerX", "x"); cy = _num(p, "centerY", "y")
            if cx is not None:
                pad_local[str(sid)] = (cx * MIL, cy * MIL, str(p.get("num", sid)), seg)
                seg_pads.setdefault(seg, []).append(str(sid))
        elif t == "PAD_NET":
            if "_array" in p:
                a = p["_array"]
                pad_nets.append((str(a[1]), str(a[2]) if len(a) > 2 else "",
                                 str(a[3]) if len(a) > 3 else "", None))
            else:
                pad_nets.append((str(sid), str(p.get("padNum", "")),
                                 str(p.get("padNet", "")), p.get("padId")))
        elif t == "POLY" and int(_num(p, "layerId") or 0) == 11:
            pts = p.get("points") or p.get("path") or []
            flat = []
            for q in pts:
                if isinstance(q, (list, tuple)) and len(q) >= 2:
                    flat += [float(q[0]), float(q[1])]
                elif isinstance(q, (int, float)):
                    flat.append(float(q))
            outline = [(flat[i] * MIL, flat[i + 1] * MIL)
                       for i in range(0, len(flat) - 1, 2)]
        elif t == "LAYER_PHYS":
            layers = max(layers, 2)
    if not comps:
        raise ValueError("epcb2 内无 COMPONENT 记录")
    # 引脚绝对坐标: PAD_NET.padId -> FOOTPRINT 内 PAD 局部坐标, 器件变换
    places, pin_xy, nets, images = {}, {}, {}, {}
    for cid, c in comps.items():
        places[cid] = (cid, c["x"], c["y"],
                       "back" if c["layer"] == 2 else "front", c["angle"])
        images[cid] = ({}, (0, 0, 0, 0), [])
    used = 0
    for cid, pad_num, net, pad_id in pad_nets:
        if cid not in comps or not net:
            continue
        loc = pad_local.get(str(pad_id)) if pad_id is not None else None
        if loc is None:  # 无 padId: 用器件原点近似, 仍计网络成员
            lx = ly = 0.0
        else:
            lx, ly = loc[0], loc[1]; used += 1
        c = comps[cid]
        if c["layer"] == 2:
            lx = -lx
        a = math.radians(c["angle"]); ca, sa = math.cos(a), math.sin(a)
        key = f"{cid}-{pad_num}"
        pin_xy[key] = (c["x"] + lx * ca - ly * sa, c["y"] + lx * sa + ly * ca)
        nets.setdefault(net, []).append(key)
        images[cid][0][pad_num] = (lx, ly)
    # 补全未连接焊盘: 器件 footprint 段 = 其 PAD_NET padId 所在段, 段内全部 PAD 实例化
    comp_seg = {}
    for cid, pad_num, net, pad_id in pad_nets:
        loc = pad_local.get(str(pad_id)) if pad_id is not None else None
        if loc is not None and cid in comps:
            comp_seg.setdefault(cid, loc[3])
    for cid, s in comp_seg.items():
        c = comps[cid]; a = math.radians(c["angle"]); ca, sa = math.cos(a), math.sin(a)
        for pid in seg_pads.get(s, []):
            lx, ly, num, _ = pad_local[pid]
            key = f"{cid}-{num}"
            if key in pin_xy:
                continue
            mx = -lx if c["layer"] == 2 else lx
            pin_xy[key] = (c["x"] + mx * ca - ly * sa, c["y"] + mx * sa + ly * ca)
            images[cid][0][num] = (mx, ly)
    if not pin_xy:
        raise ValueError("epcb2 内无 PAD_NET 记录, 无法建网络")
    for cid in images:  # footprint bbox 由焊盘局部坐标估
        pts = list(images[cid][0].values())
        if pts:
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            images[cid] = (images[cid][0], (min(xs), min(ys), max(xs), max(ys)), [])
    if len(outline) < 3:
        xs = [q[0] for q in pin_xy.values()]; ys = [q[1] for q in pin_xy.values()]
        m = 2000.0
        outline = [(min(xs) - m, min(ys) - m), (max(xs) + m, min(ys) - m),
                   (max(xs) + m, max(ys) + m), (min(xs) - m, max(ys) + m)]
    board = dict(layers=["top", "bottom"][:layers], boundary=outline,
                 keepouts=[], images=images, places=places, pin_xy=pin_xy,
                 nets=nets, wires=[], vias=[])
    board["_pad_local_matched"] = used
    board["_pad_net_total"] = len(pad_nets)
    return board

def parse_eprj3(path):
    """path: .eprj3 工程目录, 或 .epcb2 文件本身."""
    if os.path.isfile(path):
        return parse_epcb2(path)
    cands = []
    for root, _, fs in os.walk(path):
        for f in fs:
            if f.endswith(".epcb2"):
                cands.append(os.path.join(root, f))
    if not cands:
        raise ValueError("工程目录内无 pcb/*.epcb2")
    cands.sort(key=lambda p: (0 if os.sep + "pcb" + os.sep in p else 1, p))
    return parse_epcb2(cands[0])
