"""结构特征提取(与管线 struct_boost.struct_one 同源, 44特征). DSN->dict."""
#!/usr/bin/env python3
"""pRoute 布局段: DSN -> 128x128x8 特征 + 布线铜皮密度标签.

特征只用布线前信息 (unrouted.dsn): 布局坐标、引脚、网络、禁布区、层数.
标签用 reference-routed.dsn 的 (wiring ...) 走线段栅格化: 每格
sum(段长*线宽)/格面积 (无量纲铜皮覆盖率近似, 跨层求和可 >1).
plane 铺铜不计入标签 (会整片饱和, 且不是走线拥塞).

8 通道:
 0 器件密度     器件 footprint bbox 覆盖计数
 1 引脚密度     引脚点计数 (3x3 高斯平滑)
 2 RUDY 长线    信号网 HPWL >= 0.25*(板宽+板高), bbox 内均匀需求 HPWL/bbox面积
 3 RUDY 短线    其余信号网, 同上
 4 禁布区       keepout 形状 + 板外 =1
 5 电源网络密度 电源/地网 (名字正则) 的 RUDY 式需求 + 引脚点
 6 差分高速密度 差分/高速网 (名字正则: USB/CLK/TX/RX/_P/_N/D+/D- 等) 同上
 7 层容量       信号层数/4 * (1-禁布), 板外 0

坐标: DSN 单位 um. 板框 bbox 等比缩放居中放入 128x128 (保长宽比, 留边).
用法: python3 dsn_features.py <proute-bench/data 目录> <输出.npz>
"""
import json, math, os, re, sys
import numpy as np

G = 128
POWER_RE = re.compile(r"(GND|VCC|VDD|VSS|VBAT|VBUS|VIN|VOUT|PWR|EARTH|"
                      r"3V3|5V|12V|1V8|2V5|V33|V18|V3V3|\+\d+V)", re.I)
HS_RE = re.compile(r"(USB|CLK|LVDS|HDMI|ETH|MIPI|_P$|_N$|D\+|D-|DP$|DN$|TX|RX|"
                   r"SCLK|MOSI|MISO|SDIO|SWCLK|SWDIO)", re.I)

# ---------- s-expr ----------
def tokenize(text):
    toks, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c in "()":
            toks.append(c); i += 1
        elif c == '"':
            j = text.index('"', i + 1); toks.append(text[i + 1:j]); i = j + 1
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()":
                j += 1
            toks.append(text[i:j]); i = j
    return toks

def parse(text):
    toks, stack = tokenize(text), [[]]
    for t in toks:
        if t == "(":
            node = []; stack[-1].append(node); stack.append(node)
        elif t == ")":
            stack.pop()
        else:
            stack[-1].append(t)
    return stack[0][0] if stack[0] else []

def children(node, name):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]

def child(node, name):
    cs = children(node, name)
    return cs[0] if cs else None

def fnum(x):
    try: return float(x)
    except (TypeError, ValueError): return None

def nums(node, start=0):
    return [v for v in (fnum(x) for x in node[start:] if not isinstance(x, list)) if v is not None]

# ---------- DSN 结构 ----------
def parse_board(path):
    root = parse(open(path, errors="ignore").read())
    struct = child(root, "structure")
    layers = [c[1] for c in children(struct, "layer")] if struct else []
    boundary = []
    if struct:
        b = child(struct, "boundary")
        if b:
            p = child(b, "path")
            if p: boundary = nums(p, 3)  # path pcb width x y...
    pts = list(zip(boundary[0::2], boundary[1::2]))
    keepouts = []  # (kind, coords)
    if struct:
        for k in children(struct, "keepout"):
            for sh in k[1:]:
                if isinstance(sh, list) and sh and sh[0] in ("polygon", "rect", "circle", "path"):
                    keepouts.append((sh[0], nums(sh, 2 if sh[0] != "rect" else 2)))
    # library: image -> pins {pin_id:(x,y)}, outline bbox
    images = {}
    lib = child(root, "library")
    if lib:
        for img in children(lib, "image"):
            pins, xs, ys = {}, [], []
            for pin in children(img, "pin"):  # pin padstack [(rotate a)] pin_id x y [rot]
                toks = [t for t in pin[2:] if not isinstance(t, list)]
                v = [fnum(t) for t in toks[1:3]]
                if len(toks) >= 3 and None not in v:
                    pins[str(toks[0])] = (v[0], v[1]); xs.append(v[0]); ys.append(v[1])
            for ol in children(img, "outline"):
                p = child(ol, "path")
                if p:
                    v = nums(p, 3); xs += v[0::2]; ys += v[1::2]
            bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)
            kos = []
            for k in children(img, "keepout"):
                for sh in k[1:]:
                    if isinstance(sh, list) and sh and sh[0] in ("polygon", "rect", "circle", "path"):
                        v = nums(sh, 2)
                        if sh[0] in ("polygon", "path") and len(v) >= 5:
                            kos.append((min(v[1::2]), min(v[2::2]), max(v[1::2]), max(v[2::2])))
                        elif sh[0] == "rect" and len(v) >= 4:
                            kos.append(tuple(v[:4]))
                        elif sh[0] == "circle" and len(v) >= 3:
                            r = abs(v[2]) / 2
                            kos.append((v[0] - r, v[1] - r, v[0] + r, v[1] + r))
            images[str(img[1])] = (pins, bbox, kos)
    # placement: ref -> (image, x, y, side, rot)
    places = {}
    pl = child(root, "placement")
    if pl:
        for comp in children(pl, "component"):
            img = str(comp[1])
            for p in children(comp, "place"):
                v = nums(p, 2)
                if len(v) >= 2:
                    side = p[4] if len(p) > 4 and not isinstance(p[4], list) else "front"
                    rot = fnum(p[5]) if len(p) > 5 else 0.0
                    places[str(p[1])] = (img, v[0], v[1], side, rot or 0.0)
    # 引脚绝对坐标
    pin_xy = {}
    for ref, (img, x, y, side, rot) in places.items():
        pins = images.get(img, ({}, None, []))[0]
        a = math.radians(rot); ca, sa = math.cos(a), math.sin(a)
        for pid, (px, py) in pins.items():
            if side == "back":
                px = -px
            pin_xy[f"{ref}-{pid}"] = (x + px * ca - py * sa, y + px * sa + py * ca)
    # network: net -> [pin tokens]
    nets = {}
    netw = child(root, "network")
    if netw:
        for net in children(netw, "net"):
            p = child(net, "pins")
            if p:
                nets[str(net[1])] = [str(t) for t in p[1:] if not isinstance(t, list)]
    # wiring (reference-routed 才有): [(width, [(x,y)...])]
    wires, vias = [], []
    wir = child(root, "wiring")
    if wir:
        for w in children(wir, "wire"):
            p = child(w, "path")
            if p and len(p) > 3:
                v = nums(p, 2)  # path layer width x y...
                if len(v) >= 5:
                    wires.append((v[0], list(zip(v[1::2], v[2::2]))))
        for v_ in children(wir, "via"):
            v = nums(v_, 2)
            if len(v) >= 2:
                vias.append((v[0], v[1]))
    if not pts:  # 无板框: 用引脚/器件 bbox
        allxy = list(pin_xy.values()) or [(p[1], p[2]) for p in places.values()]
        xs = [q[0] for q in allxy]; ys = [q[1] for q in allxy]
        pts = [(min(xs), min(ys)), (max(xs), max(ys))]
    # 设计规则: structure/rule 的 width/clearance(um), via padstack 圆直径
    rules = {"source": "dsn-structure-rule"}
    if struct:
        for r in children(struct, "rule"):
            w = child(r, "width"); c = child(r, "clearance")
            if w and nums(w, 1): rules.setdefault("width_um", nums(w, 1)[0])
            if c and nums(c, 1): rules.setdefault("clearance_um", nums(c, 1)[0])
    if lib:
        for ps in children(lib, "padstack"):
            if "via" in str(ps[1]).lower():
                for sh in children(ps, "shape"):
                    circ = child(sh, "circle")
                    if circ and len(nums(circ, 2)) >= 1:
                        rules.setdefault("via_diam_um", nums(circ, 2)[-1])
    return dict(layers=layers, boundary=pts, keepouts=keepouts, images=images,
                places=places, pin_xy=pin_xy, nets=nets, wires=wires, vias=vias,
                rules=rules)

# ---------- 栅格化 ----------
class Grid:
    """板坐标 (um) -> 128x128, 等比缩放居中."""
    def __init__(self, pts):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        w, h = max(self.x1 - self.x0, 1.0), max(self.y1 - self.y0, 1.0)
        self.scale = (G - 4) / max(w, h)          # 格/um
        self.cell_um = 1.0 / self.scale
        self.ox = (G - w * self.scale) / 2
        self.oy = (G - h * self.scale) / 2
        self.w_mm, self.h_mm = w / 1000, h / 1000

    def xy(self, x, y):  # -> (col, row) float; DSN y 向上, 行向下
        return (self.ox + (x - self.x0) * self.scale,
                G - 1 - (self.oy + (y - self.y0) * self.scale))

    def rect_add(self, img, xa, ya, xb, yb, val):
        ca, ra = self.xy(xa, ya); cb, rb = self.xy(xb, yb)
        c0, c1 = sorted((ca, cb)); r0, r1 = sorted((ra, rb))
        c0, c1 = max(int(math.floor(c0)), 0), min(int(math.ceil(c1)), G)
        r0, r1 = max(int(math.floor(r0)), 0), min(int(math.ceil(r1)), G)
        if c1 > c0 and r1 > r0:
            img[r0:r1, c0:c1] += val

    def point_add(self, img, x, y, val=1.0):
        c, r = self.xy(x, y); ci, ri = int(round(c)), int(round(r))
        if 0 <= ci < G and 0 <= ri < G:
            img[ri, ci] += val

def blur3(img):
    k = np.array([1., 2., 1.]) / 4
    p = np.pad(img, 1, mode="edge")
    tmp = k[0] * p[:, :-2] + k[1] * p[:, 1:-1] + k[2] * p[:, 2:]
    return k[0] * tmp[:-2] + k[1] * tmp[1:-1] + k[2] * tmp[2:]

def board_mask(grid, boundary):
    """射线法点在多边形内 (格中心)."""
    if len(boundary) < 3:
        m = np.zeros((G, G), bool)
        grid.rect_add(m.astype(float), grid.x0, grid.y0, grid.x1, grid.y1, 1)
        return m > 0
    poly = np.array([grid.xy(x, y) for x, y in boundary])
    cc, rr = np.meshgrid(np.arange(G) + .5, np.arange(G) + .5)
    inside = np.zeros((G, G), bool)
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        if y1 == y2:
            continue
        cond = ((y1 > rr) != (y2 > rr)) & (cc < (x2 - x1) * (rr - y1) / (y2 - y1) + x1)
        inside ^= cond
    return inside

def features(board):
    grid = Grid(board["boundary"])
    mask = board_mask(grid, board["boundary"])
    ch = np.zeros((8, G, G), np.float32)
    # 0 器件密度: footprint bbox (旋转后取四角 bbox)
    for ref, (img, x, y, side, rot) in board["places"].items():
        _, (bx0, by0, bx1, by1), _kos = board["images"].get(img, ({}, (0, 0, 0, 0), []))
        a = math.radians(rot); ca, sa = abs(math.cos(a)), abs(math.sin(a))
        hw = (abs(bx1 - bx0) * ca + abs(by1 - by0) * sa) / 2
        hh = (abs(bx1 - bx0) * sa + abs(by1 - by0) * ca) / 2
        grid.rect_add(ch[0], x - hw, y - hh, x + hw, y + hh, 1.0)
    # 1 引脚密度
    for x, y in board["pin_xy"].values():
        grid.point_add(ch[1], x, y)
    ch[1] = blur3(ch[1])
    # 2/3/5/6 RUDY 式需求
    W, H = grid.x1 - grid.x0, grid.y1 - grid.y0
    long_thr = 0.25 * (W + H)
    n_power = n_hs = 0
    for name, pins in board["nets"].items():
        xy = [board["pin_xy"][p] for p in pins if p in board["pin_xy"]]
        if len(xy) < 2:
            continue
        xs = [q[0] for q in xy]; ys = [q[1] for q in xy]
        w = max(max(xs) - min(xs), grid.cell_um); h = max(max(ys) - min(ys), grid.cell_um)
        hpwl = w + h
        demand = hpwl / (w * h) * grid.cell_um  # 每格需求 (无量纲化)
        if POWER_RE.search(name):
            idx = 5; n_power += 1
        elif HS_RE.search(name):
            idx = 6; n_hs += 1
        else:
            idx = 2 if hpwl >= long_thr else 3
        grid.rect_add(ch[idx], min(xs), min(ys), max(xs), max(ys), demand)
        if idx in (5, 6):
            for x, y in xy:
                grid.point_add(ch[idx], x, y, 0.5)
    ch[5] = blur3(ch[5]); ch[6] = blur3(ch[6])
    # 4 禁布区
    ko = np.zeros((G, G), np.float32)
    for kind, v in board["keepouts"]:
        if kind in ("polygon", "path") and len(v) >= 5:
            xs, ys = v[1::2], v[2::2]
            grid.rect_add(ko, min(xs), min(ys), max(xs), max(ys), 1.0)  # bbox 近似
        elif kind == "rect" and len(v) >= 4:
            grid.rect_add(ko, v[0], v[1], v[2], v[3], 1.0)
        elif kind == "circle" and len(v) >= 3:
            r = abs(v[2]) / 2 if abs(v[2]) > 0 else 0
            grid.rect_add(ko, v[0] - r, v[1] - r, v[0] + r, v[1] + r, 1.0)
    for ref, (img, x, y, side, rot) in board["places"].items():
        kos = board["images"].get(img, ({}, None, []))[2]
        a = math.radians(rot); ca, sa = abs(math.cos(a)), abs(math.sin(a))
        for kx0, ky0, kx1, ky1 in kos:
            cx, cy = (kx0 + kx1) / 2, (ky0 + ky1) / 2
            if side == "back":
                cx = -cx
            hw = (abs(kx1 - kx0) * ca + abs(ky1 - ky0) * sa) / 2
            hh = (abs(kx1 - kx0) * sa + abs(ky1 - ky0) * ca) / 2
            ar = math.radians(rot)
            wx = x + cx * math.cos(ar) - cy * math.sin(ar)
            wy = y + cx * math.sin(ar) + cy * math.cos(ar)
            grid.rect_add(ko, wx - hw, wy - hh, wx + hw, wy + hh, 1.0)
    ch[4] = np.clip(ko, 0, 1)
    ch[4][~mask] = 1.0
    # 7 层容量
    ch[7] = (len(board["layers"]) / 4.0) * mask * (1 - np.clip(ko, 0, 1))
    for i in range(7):
        ch[i][~mask] = 0
    ch[4][~mask] = 1.0
    meta = dict(layers=len(board["layers"]), comps=len(board["places"]),
                pins=len(board["pin_xy"]), nets=len(board["nets"]),
                power_nets=n_power, hs_nets=n_hs, keepouts=len(board["keepouts"]),
                w_mm=round(grid.w_mm, 1), h_mm=round(grid.h_mm, 1),
                cell_um=round(grid.cell_um))
    return ch, mask, grid, meta

def label(board_ref, grid, mask):
    """走线段铜皮密度: 采样步长=半格, 每样本加 步长*线宽/格面积."""
    lab = np.zeros((G, G), np.float32)
    step = grid.cell_um / 2
    for width, pts in board_ref["wires"]:
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            seg = math.hypot(xb - xa, yb - ya)
            n = max(int(seg / step), 1)
            val = (seg / n) * width / (grid.cell_um ** 2)
            for i in range(n):
                t = (i + .5) / n
                grid.point_add(lab, xa + (xb - xa) * t, ya + (yb - ya) * t, val)
    for x, y in board_ref["vias"]:  # 过孔按 0.6mm 盘近似
        grid.point_add(lab, x, y, math.pi * 300 ** 2 / grid.cell_um ** 2)
    lab[~mask] = 0
    return lab


PITCH=0.45
def _dist_to_boundary(xy, boundary):
    """点到板框多边形各边的最小距离 (um), 向量化分块."""
    pts = np.asarray(xy, float)
    if len(boundary) < 2 or len(pts) == 0:
        return np.full(len(pts), np.nan)
    poly = np.asarray(boundary, float)
    dmin = np.full(len(pts), np.inf)
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ab = b - a
        L2 = float(ab @ ab)
        t = np.zeros(len(pts)) if L2 == 0 else np.clip(((pts - a) @ ab) / L2, 0, 1)
        proj = a + np.outer(t, ab)
        dmin = np.minimum(dmin, np.hypot(pts[:, 0] - proj[:, 0], pts[:, 1] - proj[:, 1]))
    return dmin


def _nn_distances(xy, comp):
    """每引脚到异器件最近引脚距离、同器件最近引脚距离 (um). O(n^2) 分块, n<=~3000 可用."""
    pts = np.asarray(xy, float)
    comp = np.asarray(comp)
    n = len(pts)
    nn_other = np.full(n, np.inf)
    nn_same = np.full(n, np.inf)
    for s in range(0, n, 512):
        d = np.hypot(pts[s:s + 512, None, 0] - pts[None, :, 0],
                     pts[s:s + 512, None, 1] - pts[None, :, 1])
        same = comp[s:s + 512, None] == comp[None, :]
        d[np.arange(d.shape[0]), np.arange(s, s + d.shape[0])] = np.inf
        nn_same[s:s + 512] = np.where(same, d, np.inf).min(axis=1)
        nn_other[s:s + 512] = np.where(same, np.inf, d).min(axis=1)
    return nn_other, nn_same



def struct_one(args):
    path, bid = args
    try:
        b = parse_board(path)
    except Exception as e:
        return bid, None, None, str(e)
    try:
        return bid, struct_from_board(b), None, None
    except Exception as e:
        return bid, None, None, str(e)

def struct_from_board(b):
    """board dict(parse_board 同构) -> 44 结构特征 dict. DSN 与 .eprj3 共用."""
    ch, mask, grid, meta = features(b)
    layers = max(len(b["layers"]), 1)
    cap = layers / PITCH  # 线/mm
    # RUDY 图 (与 features_board 同口径, 64 网格信号网)
    nets = b["nets"]; pin_xy_d = b["pin_xy"]
    sig = {}
    for n, pins in nets.items():
        xy = [pin_xy_d[p] for p in pins if p in pin_xy_d]
        if len(xy) >= 2 and not POWER_RE.search(n):
            sig[n] = xy
    xs = [q[0] for q in pin_xy_d.values()]; ys = [q[1] for q in pin_xy_d.values()]
    bx = [q[0] for q in b["boundary"]]; by = [q[1] for q in b["boundary"]]
    x0, x1 = (min(bx), max(bx)) if bx else (min(xs), max(xs))
    y0, y1 = (min(by), max(by)) if by else (min(ys), max(ys))
    w_mm, h_mm = (x1 - x0) / 1000, (y1 - y0) / 1000
    G = 64
    rudy = np.zeros((G, G)); pinrudy = np.zeros((G, G))
    cw, chh = (x1 - x0) / G, (y1 - y0) / G
    for xy in sig.values():
        ex = [q[0] for q in xy]; ey = [q[1] for q in xy]
        bw = max(max(ex) - min(ex), cw); bh = max(max(ey) - min(ey), chh)
        demand = ((bw + bh) / 1000) / ((bw / 1000) * (bh / 1000))
        c0 = int(np.clip((min(ex) - x0) / cw, 0, G - 1)); c1 = int(np.clip((max(ex) - x0) / cw, 0, G - 1))
        r0 = int(np.clip((min(ey) - y0) / chh, 0, G - 1)); r1 = int(np.clip((max(ey) - y0) / chh, 0, G - 1))
        rudy[r0:r1 + 1, c0:c1 + 1] += demand
        # pinRUDY: 引脚数加权需求
        pinrudy[r0:r1 + 1, c0:c1 + 1] += demand * len(xy) / max((bw + bh) / 1000, 1e-9)
    ov = np.maximum(rudy - cap, 0)
    f = {}
    for nm, m in [("rudy", rudy), ("pinrudy", pinrudy)]:
        flat = m.ravel()
        for q in (50, 75, 90, 95, 99):
            f[f"{nm}_p{q}"] = float(np.percentile(flat, q))
        f[f"{nm}_peak"] = float(flat.max())
        f[f"{nm}_top1pct_mean"] = float(np.sort(flat)[-max(int(.01*len(flat)),1):].mean())
    for t in (0.5, 0.8, 1.0, 1.5):
        f[f"rudy_over_{t}cap_frac"] = float(np.mean(rudy > t * cap))
    f["rudy_overflow_p95"] = float(np.percentile(ov, 95))
    f["rudy_overflow_frac_pos"] = float(np.mean(ov > 0))
    # 局部密度峰值 (128 图通道 0 器件 / 1 引脚)
    for nm, idx in [("devdens", 0), ("pindens", 1)]:
        m = ch[idx][mask] if mask.any() else ch[idx].ravel()
        f[f"{nm}_p95"] = float(np.percentile(m, 95)); f[f"{nm}_p99"] = float(np.percentile(m, 99))
        f[f"{nm}_peak"] = float(m.max())
        sm = blur3(blur3(ch[idx])); f[f"{nm}_smooth_peak"] = float(sm[mask].max() if mask.any() else sm.max())
    # 切割穿越密度分布: 19 位置 x 2 方向
    ratios, crossd = [], []
    for axis, (lo, hi, length_mm) in enumerate([(x0, x1, h_mm), (y0, y1, w_mm)]):
        for q in np.linspace(0.05, 0.95, 19):
            c = lo + q * (hi - lo); cc = 0
            for xy in sig.values():
                k = sum(1 for p in xy if p[axis] < c)
                if 0 < k < len(xy):
                    cc += min(k, len(xy) - k)
            ratios.append(cc / (length_mm / PITCH * layers) if length_mm > 0 else 0)
            crossd.append(cc / length_mm if length_mm > 0 else 0)
    ratios = np.array(ratios); crossd = np.array(crossd)
    f["cut19_ratio_max"] = float(ratios.max()); f["cut19_ratio_p90"] = float(np.percentile(ratios, 90))
    f["cut19_ratio_mean"] = float(ratios.mean()); f["cut19_ratio_std"] = float(ratios.std())
    f["cut19_top2_mean"] = float(np.sort(ratios)[-2:].mean())
    f["cut19_cross_per_mm_max"] = float(crossd.max())
    f["cut19_frac_over08"] = float(np.mean(ratios > 0.8))
    # 引脚可达性细化
    pin_keys = list(pin_xy_d.keys())
    pin_xy = np.array([pin_xy_d[k] for k in pin_keys], float)
    pin_comp = [k.rsplit("-", 1)[0] if "-" in k else k for k in pin_keys]
    # pin_comp 口径与 features_board 一致性不关键, 只算分布
    try:
        nn_other, nn_same = _nn_distances(pin_xy, pin_comp)
        nn_other = nn_other / 1000
        edge_d = _dist_to_boundary(pin_xy, b["boundary"]) / 1000
        for t in (0.3, 0.5, 0.8, 1.27):
            f[f"pin_nn_frac_lt{t}"] = float(np.mean(nn_other < t))
        f["pin_nn_p25"] = float(np.percentile(nn_other[np.isfinite(nn_other)], 25))
        f["pin_edge_frac_lt05"] = float(np.mean(edge_d < 0.5))
        f["pin_edge_frac_lt2"] = float(np.mean(edge_d < 2.0))
        # 逃逸拥挤: 引脚落在 rudy 超容量格的占比
        cols = np.clip(((pin_xy[:, 0] - x0) / cw).astype(int), 0, G - 1)
        rows = np.clip(((pin_xy[:, 1] - y0) / chh).astype(int), 0, G - 1)
        f["pin_in_overflow_frac"] = float(np.mean(rudy[rows, cols] > cap))
        f["pin_rudy_at_pin_p90"] = float(np.percentile(rudy[rows, cols], 90))
    except Exception:
        pass
    return f



def rule_features(board):
    """规则辅助特征(不进 44 特征 GBM, 不改变已报 AUC; 用作风险标记与
    下一轮重训输入): 线宽/间距/过孔直径/keepout 面积占比/规则 pitch
    相对模型容量假设 PITCH=0.45mm 的比值。规则缺失明标 unknown,
    不填 0 冒充。keepout 面积用 bbox 近似(与栅格化同口径)。"""
    r = dict(board.get("rules") or {})
    w, c = r.get("width_um"), r.get("clearance_um")
    pitch_mm = (w + c) / 1000 if w and c else None
    bx = [q[0] for q in board["boundary"]]; by = [q[1] for q in board["boundary"]]
    area = max((max(bx) - min(bx)) * (max(by) - min(by)), 1.0)
    ko_area = 0.0
    for kind, v in board.get("keepouts", []):
        if kind in ("polygon", "path") and len(v) >= 5:
            xs, ys = v[1::2], v[2::2]
            ko_area += (max(xs) - min(xs)) * (max(ys) - min(ys))
        elif kind == "rect" and len(v) >= 4:
            ko_area += abs(v[2] - v[0]) * abs(v[3] - v[1])
        elif kind == "circle" and len(v) >= 3:
            ko_area += math.pi * (abs(v[2]) / 2) ** 2
    img_kos = [ko for _, (_, _, kos) in board.get("images", {}).items() for ko in kos]
    for kx0, ky0, kx1, ky1 in img_kos:  # footprint 内 keepout(局部坐标, 面积近似)
        ko_area += abs(kx1 - kx0) * abs(ky1 - ky0)
    known = pitch_mm is not None
    return dict(
        rule_width_um=w, rule_clearance_um=c,
        rule_via_diam_um=r.get("via_diam_um"),
        rule_pitch_mm=round(pitch_mm, 3) if known else None,
        rule_pitch_ratio_vs_model=round(pitch_mm / PITCH, 3) if known else None,
        capacity_scale_if_rule_applied=round(PITCH / pitch_mm, 3) if known else None,
        keepout_count=len(board.get("keepouts", [])) + len(img_kos),
        keepout_area_frac=round(min(ko_area / area, 1.0), 4),
        keepout_source=r.get("keepout_source", "parsed" if board.get("keepouts") else "none-found"),
        rule_source=r.get("source", "unknown"),
        rule_known=known,
        rule_caution=(None if known and 0.7 <= pitch_mm / PITCH <= 1.5 else
                      ("规则 pitch 与模型容量假设差 >1.5 倍, 概率仅供参考"
                       if known else "未读到设计规则, 模型对规则失明, 概率仅供参考")),
    )
