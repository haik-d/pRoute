#!/usr/bin/env python3
"""pRoute 布局段 v3 附加特征: net class 线宽/间距加权通道 (3 通道).

v2 的 RUDY/MST 通道对所有网络等权, 但标签是铜皮密度 (段长 x 线宽),
宽线网络 (电源类等) 的铜皮贡献被低估. DSN 的 (network (class ...))
里有每类的 (rule (width) (clearance)), 本脚本据此加权:

 0 线宽加权 MST 走廊   全部网络 MST 边 L 形栅格化, 权重 = 线宽/默认类线宽
                       (截断 [0.4, 6]), blur x2. 口径同 v2 通道 9+10 但加权.
 1 线宽加权 RUDY 总需求 v2 通道 8 的需求乘同一权重, blur.
 2 占用加权 MST 走廊   权重 = (线宽+间距)/(默认类线宽+间距), 截断 [0.4, 6],
                       blur x2. 拥塞占用看的是线宽+间距, 不只是铜皮.

覆盖现实 (2026-12-22 全量扫描): 1142 块板都有 kicad_default 类且带 rule;
只有 313 块 (27%) 有非默认类, 以 Power/power/PWR 为主, 无 diff_pair 定义.
所以这组通道在 73% 的板上退化为等权组合, 增益上限有限, 报告里明说.

用法: python3 netclass_features.py <PCBench目录> <输出前缀>
输出: <前缀>_X.npy (float16, N x 3 x 128 x 128, 行序同 v2 的 order),
      <前缀>_meta.json (逐板类统计)
"""
import json, math, os, sys
from multiprocessing import Pool
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsn_features import G, parse, child, children, parse_board, Grid, board_mask, blur3
from dsn_features_v2 import mst_edges, raster_l

NCH = 3


def net_class_rules(path):
    """返回 {net名: (width_um, clearance_um)}, (默认类宽, 默认间距), 类统计."""
    root = parse(open(path, errors="ignore").read())
    netw = child(root, "network")
    classes = []
    if netw:
        for c in children(netw, "class"):
            name = str(c[1])
            nets = [str(t) for t in c[2:] if not isinstance(t, list)]
            width = clearance = None
            rule = child(c, "rule")
            if rule:
                wn, cn = child(rule, "width"), child(rule, "clearance")
                if wn:
                    width = float(wn[1])
                if cn:
                    clearance = float(cn[1])
            classes.append((name, nets, width, clearance))
    default = next((c for c in classes
                    if c[0].lower() in ("kicad_default", "default")), None)
    dw = default[2] if default and default[2] else 250.0
    dc = default[3] if default and default[3] else 200.0
    net_rule = {}
    for name, nets, width, clearance in classes:
        w = width if width else dw
        cl = clearance if clearance else dc
        for net in nets:
            net_rule[net] = (w, cl)
    stats = dict(
        n_classes=len(classes),
        n_nondefault=sum(1 for c in classes
                         if c[0].lower() not in ("kicad_default", "default")),
        default_width=dw, default_clearance=dc,
        max_width=max([c[2] for c in classes if c[2]] or [dw]),
        nets_in_classes=len(net_rule))
    return net_rule, (dw, dc), stats


def features_nc(board, net_rule, default):
    grid = Grid(board["boundary"])
    mask = board_mask(grid, board["boundary"])
    dw, dc = default
    mst_w = np.zeros((G, G), np.float32)    # 线宽加权
    mst_occ = np.zeros((G, G), np.float32)  # 占用加权
    rudy_w = np.zeros((G, G), np.float32)
    for name, pins in board["nets"].items():
        xy = [board["pin_xy"][p] for p in pins if p in board["pin_xy"]]
        if len(xy) < 2:
            continue
        w_um, cl_um = net_rule.get(name, default)
        w_rel = min(max(w_um / dw, 0.4), 6.0)
        occ_rel = min(max((w_um + cl_um) / (dw + dc), 0.4), 6.0)
        xs = [q[0] for q in xy]; ys = [q[1] for q in xy]
        bw = max(max(xs) - min(xs), grid.cell_um)
        bh = max(max(ys) - min(ys), grid.cell_um)
        demand = (bw + bh) / (bw * bh) * grid.cell_um
        grid.rect_add(rudy_w, min(xs), min(ys), max(xs), max(ys),
                      demand * w_rel)
        if len(xy) <= 300:
            for i, j in mst_edges(xy):
                # raster_l 固定半权重; 用权重缩放整图不可行 (逐网不同),
                # 故临时图栅格化再加权累加. 网数中位 38, 成本可接受.
                tmp = np.zeros((G, G), np.float32)
                raster_l(grid, tmp, xy[i][0], xy[i][1], xy[j][0], xy[j][1])
                mst_w += tmp * w_rel
                mst_occ += tmp * occ_rel
    ch = np.zeros((NCH, G, G), np.float32)
    ch[0] = blur3(blur3(mst_w))
    ch[1] = blur3(rudy_w)
    ch[2] = blur3(blur3(mst_occ))
    for i in range(NCH):
        ch[i][~mask] = 0
    return ch


def process(args):
    name, d = args
    try:
        path = os.path.join(d, "unrouted.dsn")
        board = parse_board(path)
        net_rule, default, stats = net_class_rules(path)
        ch = features_nc(board, net_rule, default)
        stats["board"] = name
        stats["nets"] = len(board["nets"])
        stats["nets_wide"] = sum(
            1 for net in board["nets"]
            if net_rule.get(net, default)[0] >= 1.5 * default[0])
        return name, ch.astype(np.float16), stats
    except Exception as e:
        return name, None, f"{type(e).__name__}: {e}"


def main():
    data_dir, prefix = sys.argv[1], sys.argv[2]
    names = sorted(d for d in os.listdir(data_dir)
                   if os.path.isdir(os.path.join(data_dir, d)))
    print(f"{len(names)} board dirs", flush=True)
    X = np.lib.format.open_memmap(prefix + "_X.npy", mode="w+",
                                  dtype=np.float16, shape=(len(names), NCH, G, G))
    idx = {n: i for i, n in enumerate(names)}
    metas, fails = [], []
    done = 0
    with Pool(2) as pool:
        for name, payload, meta in pool.imap_unordered(
                process, [(n, os.path.join(data_dir, n)) for n in names],
                chunksize=4):
            done += 1
            if payload is None:
                fails.append((name, meta))
            else:
                X[idx[name]] = payload
                metas.append(meta)
            if done % 200 == 0:
                print(f"{done}/{len(names)} ok={len(metas)} fail={len(fails)}",
                      flush=True)
    X.flush()
    metas.sort(key=lambda m: idx[m["board"]])
    json.dump(dict(order=names, metas=metas, fails=fails),
              open(prefix + "_meta.json", "w"), ensure_ascii=False)
    n_nondefault = sum(1 for m in metas if m["n_nondefault"] > 0)
    n_wide = sum(1 for m in metas if m["nets_wide"] > 0)
    print(f"done ok={len(metas)} fail={len(fails)} "
          f"boards_with_nondefault_class={n_nondefault} "
          f"boards_with_wide_nets={n_wide}")
    for n, e in fails[:20]:
        print("FAIL", n, e)


if __name__ == "__main__":
    main()
