"""嘉立创EDA .eprj3 工程 -> board dict(与 struct_features.parse_board 同构, 单位 um).

格式: .eprj3 为文件夹工程, PCB 在 pcb/*.epcb2; 每行一条记录
{"type":..,"id":..,"ticket":..}||{载荷}| , 文件内依次拼接 SYMBOL/FOOTPRINT/
DEVICE/PCB 多个文档段(DOCHEAD 分隔, 载荷含 docType/uuid/editVersion)。
真实编辑器导出字段(2026-12-25 在 6 块公开真实工程上核对, 见 README):
COMPONENT 载荷 x/y(mil)/angle/layerId(1=顶层,2=底层), shell id 为哈希;
器件的 footprint 由 ATTR 记录(parentId=器件 id, key="Footprint",
value=FOOTPRINT 段 uuid)关联; PAD 在 FOOTPRINT 段内, id 段内唯一
(各段重复 e1/e2...), 载荷 num/centerX/centerY(mil);
PAD_NET 的 shell id 是 JSON 数组字符串 '["PAD_NET",器件id,焊盘号,焊盘id]',
载荷只有 padNet; 板框为 PCB 段内 layerId=11 的 POLY, path 为命令式数组
(['R',x,y,w,h,角,圆角] 矩形 / [x,y,'L',x,y] 线段 / [x,y,'ARC',角,x,y] 弧 /
['CIRCLE',cx,cy,r] 孔), 可多段拼接; 铜层数数 PCB 段 LAYER 的 layerType
(TOP/BOTTOM/INNER_*)。底层器件焊盘局部坐标镜像 Y(与已布线板 LINE 端点
核对: 键盘板底层 359 焊盘中位距 0 mil, 镜像 X 则中位 129.5 mil)。
兼容旧写法: PAD_NET 载荷 padNum/padNet/padId、旧数组行、纯 JSON 行、
POLY points。只读解析, 不写工程。footprint 未嵌入工程的器件焊盘
退化为器件原点近似, 匹配数见 board['_pad_local_matched']/
['_pad_net_total'], 调用方应明标。
"""
import json, math, os

MIL = 25.4  # mil -> um

def _records(path):
    for line in open(path, errors="ignore"):
        line = line.strip()
        if not line or line.endswith("|||"):
            continue  # 空行 / 删除墓碑记录 shell|||
        line = line.rstrip("|").strip()
        shell, payload = {}, {}
        try:
            if "||" in line:
                a, b = line.split("||", 1)
                if not b.strip():
                    continue  # 删除墓碑记录: shell|||
                shell = json.loads(a); payload = json.loads(b)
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

def _poly_points(p):
    """POLY 载荷 -> [(x,y),...] mil。path 命令式数组或 points 列表。"""
    pts = []
    path = p.get("path")
    if isinstance(path, list) and path:
        i = 0
        def nums(k):
            nonlocal i
            out = []
            while i < len(path) and len(out) < k:
                if isinstance(path[i], (int, float)):
                    out.append(float(path[i])); i += 1
                else:
                    break
            return out
        while i < len(path):
            tok = path[i]
            if isinstance(tok, (int, float)):  # 起点/裸坐标对
                v = nums(2)
                if len(v) == 2:
                    pts.append((v[0], v[1]))
            elif tok == "R":  # 矩形 x,y,w,h,angle,corner; y 为上边, 向下 h
                i += 1; v = nums(6)
                if len(v) >= 4:
                    x, y, w, h = v[:4]
                    ang = v[4] if len(v) > 4 else 0.0
                    dx = -w if ang == 180 else w
                    dy = h if ang == 180 else -h
                    pts += [(x, y), (x + dx, y), (x + dx, y + dy), (x, y + dy)]
            elif tok == "CIRCLE":
                i += 1; v = nums(3)
                if len(v) >= 2:
                    pts.append((v[0], v[1]))
            elif tok == "ARC":  # ARC 角 x y
                i += 1; v = nums(3)
                if len(v) == 3:
                    pts.append((v[1], v[2]))
            elif isinstance(tok, str):  # L 等命令后跟坐标对
                i += 1; v = nums(2)
                if len(v) == 2:
                    pts.append((v[0], v[1]))
            else:
                i += 1
        return pts
    raw = p.get("points") or []
    flat = []
    for q in raw:
        if isinstance(q, dict) and "x" in q and "y" in q:
            pts.append((float(q["x"]), float(q["y"])))
        elif isinstance(q, (list, tuple)) and len(q) >= 2:
            pts.append((float(q[0]), float(q[1])))
        elif isinstance(q, (int, float)):
            flat.append(float(q))
    pts += [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]
    return pts

def parse_epcb2(path):
    comps, pad_nets, outline = {}, [], []
    rules = {"source": "eprj3-scan"}; keepouts = []
    seg = -1; seg_doc = {}          # seg -> (docType, uuid)
    seg_pads = {}                   # seg -> {pad_id: (lx_um, ly_um, num)}
    comp_fp_uuid = {}               # comp_id -> footprint 段 uuid
    copper = 0
    for shell, p in _records(path):
        t, sid = shell.get("type"), shell.get("id")
        if t == "DOCHEAD":
            seg += 1; seg_doc[seg] = (p.get("docType"), p.get("uuid")); continue
        doc = seg_doc.get(seg, (None, None))[0]
        if t == "COMPONENT":
            x = _num(p, "positionX", "x"); y = _num(p, "positionY", "y")
            if x is None and "_array" in p and len(p["_array"]) >= 6:
                a = p["_array"]; x, y = float(a[4]), float(a[5])
            if x is not None and y is not None:
                comps[str(sid)] = dict(x=x * MIL, y=y * MIL,
                    angle=_num(p, "angle", "rotation") or 0.0,
                    layer=int(_num(p, "layerId", "layer") or 1))
        elif t == "PAD":
            cx = _num(p, "centerX", "x"); cy = _num(p, "centerY", "y")
            if cx is not None and cy is not None:
                seg_pads.setdefault(seg, {})[str(sid)] = (
                    cx * MIL, cy * MIL, str(p.get("num", sid)))
        elif t == "ATTR" and p.get("key") == "Footprint" and p.get("parentId"):
            comp_fp_uuid[str(p["parentId"])] = p.get("value")
        elif t == "PAD_NET":
            cid = pad_num = pad_id = None
            if "_array" in p:
                a = p["_array"]
                cid = str(a[1]); pad_num = str(a[2]) if len(a) > 2 else ""
                pad_id = a[3] if len(a) > 3 else None
            else:
                # 真实格式: shell id = '["PAD_NET",器件id,焊盘号,焊盘id]'
                try:
                    arr = json.loads(sid) if isinstance(sid, str) else None
                except ValueError:
                    arr = None
                if isinstance(arr, list) and len(arr) >= 4:
                    cid, pad_num, pad_id = str(arr[1]), str(arr[2]), arr[3]
                else:
                    cid = str(sid); pad_num = str(p.get("padNum", ""))
                    pad_id = p.get("padId")
            pad_nets.append((cid, pad_num, str(p.get("padNet", "")), pad_id))
        elif t == "POLY" and int(_num(p, "layerId") or 0) == 11 \
                and doc in (None, "PCB"):
            outline += [(x * MIL, y * MIL) for x, y in _poly_points(p)]
        elif t and ("RULE" in str(t).upper() or "DRC" in str(t).upper()):
            # 规则记录字段名随版本变, 通用抓取 width/clearance/via 数值(mil)
            for k, v in p.items():
                if not isinstance(v, (int, float)):
                    continue
                lk = str(k).lower()
                if "width" in lk and "width_um" not in rules:
                    rules["width_um"] = v * MIL
                elif ("clearance" in lk or "spacing" in lk) and "clearance_um" not in rules:
                    rules["clearance_um"] = v * MIL
                elif "via" in lk and ("diam" in lk or "size" in lk) and "via_diam_um" not in rules:
                    rules["via_diam_um"] = v * MIL
        elif t and "KEEPOUT" in str(t).upper():
            pts = _poly_points(p)
            if len(pts) >= 2:
                xs = [q[0] * MIL for q in pts]; ys = [q[1] * MIL for q in pts]
                keepouts.append(("rect", [min(xs), min(ys), max(xs), max(ys)]))
        elif t == "LAYER" and doc == "PCB":
            lt = str(p.get("layerType", ""))
            if lt in ("TOP", "BOTTOM") or lt.startswith("INNER"):
                copper += 1
    if not comps:
        raise ValueError("epcb2 内无 COMPONENT 记录")
    layers = copper if copper >= 2 else 2
    fp_seg_by_uuid = {u: s for s, (d, u) in seg_doc.items()
                      if d == "FOOTPRINT" and u}
    def pad_local(cid, pad_id):
        """(lx, ly, num, seg) 或 None。先器件 footprint 段, 再全段唯一 id 回退。"""
        if pad_id is None:
            return None
        pid = str(pad_id)
        s = fp_seg_by_uuid.get(comp_fp_uuid.get(cid))
        if s is not None and pid in seg_pads.get(s, {}):
            return seg_pads[s][pid] + (s,)
        hits = [(s2, seg_pads[s2][pid]) for s2 in seg_pads if pid in seg_pads[s2]]
        if len(hits) == 1:
            return hits[0][1] + (hits[0][0],)
        return None
    places, pin_xy, nets, images = {}, {}, {}, {}
    for cid, c in comps.items():
        places[cid] = (cid, c["x"], c["y"],
                       "back" if c["layer"] == 2 else "front", c["angle"])
        images[cid] = ({}, (0, 0, 0, 0), [])
    def place_pin(cid, pad_num, lx, ly):
        c = comps[cid]
        my = -ly if c["layer"] == 2 else ly  # 底层镜像 Y(真实板核对)
        a = math.radians(c["angle"]); ca, sa = math.cos(a), math.sin(a)
        key = f"{cid}-{pad_num}"
        pin_xy[key] = (c["x"] + lx * ca - my * sa, c["y"] + lx * sa + my * ca)
        images[cid][0][pad_num] = (lx, my)
        return key
    used = 0; attempted = 0; comp_seg = {}
    for cid, pad_num, net, pad_id in pad_nets:
        if cid not in comps or not net:
            continue
        attempted += 1
        loc = pad_local(cid, pad_id)
        if loc is None:  # footprint 未嵌入等: 用器件原点近似, 仍计网络成员
            lx = ly = 0.0
        else:
            lx, ly = loc[0], loc[1]; used += 1
            comp_seg.setdefault(cid, loc[3])
        key = place_pin(cid, pad_num, lx, ly)
        nets.setdefault(net, []).append(key)
    # 补全未连接焊盘: 器件 footprint 段内全部 PAD 实例化
    for cid, c in comps.items():
        s = fp_seg_by_uuid.get(comp_fp_uuid.get(cid), comp_seg.get(cid))
        if s is None:
            continue
        for lx, ly, num in seg_pads.get(s, {}).values():
            if f"{cid}-{num}" not in pin_xy:
                place_pin(cid, num, lx, ly)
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
    rules["keepout_source"] = "eprj3-scan"
    board = dict(layers=["top", "bottom"] + [f"inner{i}" for i in range(layers - 2)],
                 boundary=outline, keepouts=keepouts, images=images, places=places,
                 pin_xy=pin_xy, nets=nets, wires=[], vias=[], rules=rules)
    board["_pad_local_matched"] = used
    # 分母: 有网络且器件存在的 PAD_NET(空网络=未连接焊盘, 不算匹配失败)
    board["_pad_net_total"] = attempted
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
