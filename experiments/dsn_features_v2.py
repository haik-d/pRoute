#!/usr/bin/env python3
"""pRoute 布局段 v2 特征: 在 v1 的 8 通道上加 7 通道.

新增:
 8 RUDY 总需求   全部网络 (含电源/高速) 的均匀需求, blur
 9 MST 走廊密度  信号+高速网引脚最小生成树边按两种 L 形曼哈顿路径各半权重
                 栅格化 (实际走线走行列走廊, 不是对角线), blur x2
10 电源 MST 密度 电源/地网同上, blur x2 (电源走线粗, 单独一通道)
11 引脚密度粗尺度 引脚点 blur x6 (大尺度热点先验)
12 物理格宽     log10(cell_mm) 常数通道 (v1 格边长差 9 倍无从知晓)
13 到板边距离   板内 EDT / 16 格截断 (边缘走线先验)
14 MST 直线密度 信号网 MST 边直线栅格化, blur x1 (比 L 形更锐的走廊)

标签与 v1 相同: reference-routed.dsn wiring 铜皮密度, plane 不计.
额外算标签覆盖率: wiring 中出现的网络数 / network 总网络数,
覆盖太低的板标签只覆盖一部分走线, 训练时过滤.

用法: python3 dsn_features_v2.py <PCBench目录> <输出前缀>
输出: <前缀>_X.npy (float16, N x 15 x 128 x 128), _Y.npy, _M.npy, _meta.json
每块板一个子目录, 内含 unrouted.dsn 与 reference-routed.dsn.
"""
import json, math, os, sys
from multiprocessing import Pool
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsn_features import (G, POWER_RE, HS_RE, parse, child, children,
                          parse_board, features, label, blur3)

NCH = 15


def mst_edges(xy):
    """Prim, xy: list[(x,y)] -> 边列表 [(i,j)] (Manhattan 距离)."""
    n = len(xy)
    if n < 2:
        return []
    in_tree = [False] * n
    in_tree[0] = True
    best = [(abs(xy[i][0] - xy[0][0]) + abs(xy[i][1] - xy[0][1]), 0)
            for i in range(n)]
    edges = []
    for _ in range(n - 1):
        j, dmin = -1, None
        for i in range(n):
            if not in_tree[i] and (dmin is None or best[i][0] < dmin):
                j, dmin = i, best[i][0]
        if j < 0:
            break
        in_tree[j] = True
        edges.append((best[j][1], j))
        xj, yj = xy[j]
        for i in range(n):
            if not in_tree[i]:
                d = abs(xy[i][0] - xj) + abs(xy[i][1] - yj)
                if d < best[i][0]:
                    best[i] = (d, j)
    return edges


def raster_seg(grid, img, xa, ya, xb, yb, weight=1.0):
    seg = math.hypot(xb - xa, yb - ya)
    step = grid.cell_um / 2
    n = max(int(seg / step), 1)
    val = weight * (seg / n) / grid.cell_um  # 长度密度: 每格走线长度 / 格宽
    for i in range(n):
        t = (i + .5) / n
        grid.point_add(img, xa + (xb - xa) * t, ya + (yb - ya) * t, val)


def raster_l(grid, img, xa, ya, xb, yb):
    """两种 L 形曼哈顿路径各半权重."""
    raster_seg(grid, img, xa, ya, xb, ya, 0.5)
    raster_seg(grid, img, xb, ya, xb, yb, 0.5)
    raster_seg(grid, img, xa, ya, xa, yb, 0.5)
    raster_seg(grid, img, xa, yb, xb, yb, 0.5)


def features_v2(board):
    ch8, mask, grid, meta = features(board)
    ch = np.zeros((NCH, G, G), np.float32)
    ch[:8] = ch8
    W, H = grid.x1 - grid.x0, grid.y1 - grid.y0
    mst_sig = np.zeros((G, G), np.float32)
    mst_pwr = np.zeros((G, G), np.float32)
    mst_line = np.zeros((G, G), np.float32)
    rudy_total = np.zeros((G, G), np.float32)
    for name, pins in board["nets"].items():
        xy = [board["pin_xy"][p] for p in pins if p in board["pin_xy"]]
        if len(xy) < 2:
            continue
        xs = [q[0] for q in xy]; ys = [q[1] for q in xy]
        w = max(max(xs) - min(xs), grid.cell_um)
        h = max(max(ys) - min(ys), grid.cell_um)
        demand = (w + h) / (w * h) * grid.cell_um
        grid.rect_add(rudy_total, min(xs), min(ys), max(xs), max(ys), demand)
        is_pwr = bool(POWER_RE.search(name))
        img = mst_pwr if is_pwr else mst_sig
        if len(xy) <= 300:  # 超大电源网 MST O(n^2) 且走廊意义低
            for i, j in mst_edges(xy):
                raster_l(grid, img, xy[i][0], xy[i][1], xy[j][0], xy[j][1])
                if not is_pwr:
                    raster_seg(grid, mst_line, xy[i][0], xy[i][1],
                               xy[j][0], xy[j][1])
    ch[8] = blur3(rudy_total)
    ch[9] = blur3(blur3(mst_sig))
    ch[10] = blur3(blur3(mst_pwr))
    pin_raw = np.zeros((G, G), np.float32)
    for x, y in board["pin_xy"].values():
        grid.point_add(pin_raw, x, y)
    coarse = pin_raw
    for _ in range(6):
        coarse = blur3(coarse)
    ch[11] = coarse
    ch[12] = math.log10(max(grid.cell_um, 1.0) / 1000.0) * mask
    try:
        from scipy.ndimage import distance_transform_edt
        ch[13] = np.minimum(distance_transform_edt(mask) / 16.0, 1.0)
    except Exception:
        d = mask.astype(np.float32)
        for _ in range(8):
            d = blur3(d)
        ch[13] = d
    ch[14] = blur3(mst_line)
    for i in range(NCH):
        if i != 4:
            ch[i][~mask] = 0
    return ch, mask, grid, meta


def wiring_net_coverage(ref_path, total_nets):
    try:
        root = parse(open(ref_path, errors="ignore").read())
        wir = child(root, "wiring")
        names = set()
        if wir:
            for w in children(wir, "wire"):
                net = child(w, "net")
                if net and len(net) > 1:
                    names.add(str(net[1]))
        return len(names), (len(names) / total_nets if total_nets else 0.0)
    except Exception:
        return 0, 0.0


def process(args):
    name, d = args
    try:
        unrouted = os.path.join(d, "unrouted.dsn")
        ref = os.path.join(d, "reference-routed.dsn")
        if not (os.path.exists(unrouted) and os.path.exists(ref)):
            return name, None, "missing dsn"
        b = parse_board(unrouted)
        ch, mask, grid, meta = features_v2(b)
        refb = parse_board(ref)
        lab = label(refb, grid, mask)
        routed_nets, coverage = wiring_net_coverage(ref, len(b["nets"]))
        meta.update(board=name, wires=len(refb["wires"]), vias=len(refb["vias"]),
                    routed_nets=routed_nets, coverage=round(coverage, 3),
                    label_mean=float(lab[mask].mean()) if mask.any() else 0.0,
                    label_p95=float(np.percentile(lab[mask], 95)) if mask.any() else 0.0,
                    label_max=float(lab.max()),
                    mask_frac=float(mask.mean()))
        return name, (ch.astype(np.float16), lab, mask), meta
    except Exception as e:
        return name, None, f"{type(e).__name__}: {e}"


def main():
    data_dir, prefix = sys.argv[1], sys.argv[2]
    names = sorted(d for d in os.listdir(data_dir)
                   if os.path.isdir(os.path.join(data_dir, d)))
    print(f"{len(names)} board dirs", flush=True)
    X = np.lib.format.open_memmap(prefix + "_X.npy", mode="w+",
                                  dtype=np.float16, shape=(len(names), NCH, G, G))
    Y = np.lib.format.open_memmap(prefix + "_Y.npy", mode="w+",
                                  dtype=np.float32, shape=(len(names), G, G))
    M = np.lib.format.open_memmap(prefix + "_M.npy", mode="w+",
                                  dtype=bool, shape=(len(names), G, G))
    metas, fails = [], []
    idx = {n: i for i, n in enumerate(names)}
    done = 0
    with Pool(4) as pool:
        for name, payload, meta in pool.imap_unordered(
                process, [(n, os.path.join(data_dir, n)) for n in names],
                chunksize=4):
            done += 1
            if payload is None:
                fails.append((name, meta))
            else:
                ch, lab, mask = payload
                i = idx[name]
                X[i] = ch; Y[i] = lab; M[i] = mask
                metas.append(meta)
            if done % 100 == 0:
                print(f"{done}/{len(names)} ok={len(metas)} fail={len(fails)}",
                      flush=True)
    X.flush(); Y.flush(); M.flush()
    metas.sort(key=lambda m: idx[m["board"]])
    json.dump(dict(order=names, metas=metas, fails=fails),
              open(prefix + "_meta.json", "w"), ensure_ascii=False)
    print(f"done ok={len(metas)} fail={len(fails)}")
    for n, e in fails[:20]:
        print("FAIL", n, e)


if __name__ == "__main__":
    main()
