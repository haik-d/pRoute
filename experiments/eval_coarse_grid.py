#!/usr/bin/env python3
"""pRoute 布局段: 粗网格 (64/32/16) 正式评估口径.

背景: v2 报告里 32x32 Pearson 0.471 是快速估算 (块内简单平均含板外零格,
只留板内占比 >1/2 的块). 本脚本把口径定死并做同口径对比:

主口径 (masked-mean):
  - 128x128 预测/标签/RUDY 按 kxk 分块 (k=2/4/8 -> 64/32/16);
  - 块值 = 块内板内格的平均值 (板外格不进分子也不进分母);
  - 只保留板内格数 >= 块格数一半的块 (边缘块至少一半在板内才算数);
  - 逐板 Pearson / 热点 AUC (板内块标签 top10%) 再对板取平均,
    与 128 口径同法. 10 块板 RUDY 通道恒零, Pearson 无定义, 按 NaN 跳过.
敏感性 (只在 32x32 报): 全块 (含板外, 形状相关会虚高)、v2 快速口径
(简单平均 + 板内占比>1/2)、只留整块在板内的块.

另报产品向指标 (32x32 与 128): 预测 top10% 区域捕获的标签铜皮质量占比、
与真实 top10% 区域的重合率. 以及 U-Net-RUDY 逐板 Pearson 差的
bootstrap 95% CI (按板重采样 2000 次, 固定种子).

用法: python3 eval_coarse_grid.py <特征前缀> <oof预测.npy> <输出.json>
      [--pred-name unet_v2] [--fold 0]   # --fold 只评该折的板 (单折模型对比)
"""
import argparse, json, math
import numpy as np

SEED = 20261222


def pearson(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else float("nan")


def auc(score, y):
    # 向量化平均秩 (与 v2 的逐元素版等价, 并列取平均秩)
    order = np.argsort(score, kind="mergesort")
    s = score[order]
    _, first, counts = np.unique(s, return_index=True, return_counts=True)
    avg_rank = first + (counts - 1) / 2
    ranks_sorted = np.repeat(avg_rank, counts)
    ranks = np.empty(len(score), float)
    ranks[order] = ranks_sorted
    P, N = int(y.sum()), len(y) - int(y.sum())
    return float((ranks[y == 1].sum() - P * (P - 1) / 2) / (P * N))


def load_kept(prefix):
    X = np.load(prefix + "_X.npy", mmap_mode="r")
    Y = np.load(prefix + "_Y.npy", mmap_mode="r")
    M = np.load(prefix + "_M.npy", mmap_mode="r")
    d = json.load(open(prefix + "_meta.json"))
    idx = {n: i for i, n in enumerate(d["order"])}
    metas = [m for m in d["metas"]
             if m["coverage"] >= 0.35 and m["wires"] >= 20 and m["pins"] >= 20
             and m["comps"] >= 5 and m["label_mean"] > 0.01
             and m["mask_frac"] > 0.15]
    rows = np.array([idx[m["board"]] for m in metas])
    return X, np.asarray(Y[rows], np.float32), np.asarray(M[rows]), rows, metas


def fold_of(metas):
    """与 train_layout_unet_v2 相同的蛇形 4 折划分, 返回每块板的折号."""
    order = np.argsort([-m["pins"] for m in metas])
    fold = np.zeros(len(metas), int)
    for j, i in enumerate(order):
        fold[i] = j % 4 if (j // 4) % 2 == 0 else 3 - j % 4
    return fold


def block_sum(a, mask, k):
    n, s = a.shape[0], 128 // k
    return np.where(mask, a, 0).reshape(n, s, k, s, k).sum(axis=(2, 4))


def masked_pool(a, mask, cnt, k):
    """块值 = 板内格平均; cnt 为每块板内格数."""
    return np.where(cnt > 0, block_sum(a, mask, k) / np.maximum(cnt, 1), 0)


def board_rows(pred_b, lab_b, sel):
    """pred_b/lab_b/sel: (n,s,s) 块级图与入选块. 逐板指标."""
    rows = []
    for i in range(len(lab_b)):
        y, p = lab_b[i][sel[i]], pred_b[i][sel[i]]
        kk = max(int(round(0.10 * len(y))), 1)
        hot = np.zeros(len(y), int)
        hot[np.argpartition(-y, kk - 1)[:kk]] = 1
        pred_top = np.zeros(len(y), bool)
        pred_top[np.argpartition(-p, kk - 1)[:kk]] = True
        rows.append(dict(
            pearson=pearson(p, y), hotspot_auc=auc(p, hot),
            capture=float(y[pred_top].sum() / y.sum()) if y.sum() > 0 else float("nan"),
            overlap=float((pred_top & (hot == 1)).sum() / kk)))
    return rows


def summarize(rows):
    return {key: dict(mean=float(np.nanmean([r[key] for r in rows])),
                      median=float(np.nanmedian([r[key] for r in rows])),
                      p10=float(np.nanpercentile([r[key] for r in rows], 10)),
                      p90=float(np.nanpercentile([r[key] for r in rows], 90)))
            for key in rows[0]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix"); ap.add_argument("oof"); ap.add_argument("out")
    ap.add_argument("--pred-name", default="unet_v2")
    ap.add_argument("--fold", type=int, default=-1,
                    help="只评该折板 (单折模型与 v2 同折对比用); -1=全部")
    args = ap.parse_args()

    X, Y, M, rows_idx, metas = load_kept(args.prefix)
    n = len(metas)
    fold = fold_of(metas)
    keep = np.ones(n, bool) if args.fold < 0 else fold == args.fold
    print(f"kept {n} boards, evaluating {int(keep.sum())}"
          + ("" if args.fold < 0 else f" (fold {args.fold})"), flush=True)

    pred = np.load(args.oof).astype(np.float32)
    assert pred.shape == (n, 128, 128), pred.shape

    def channels(chs):
        # 先切通道再切行: X[rows] 会把整块 float16 特征复制一遍 (约 500MB)
        s = np.zeros((n, 128, 128), np.float32)
        for c in chs:
            s += np.asarray(X[:, c][rows_idx], np.float32)
        return s

    methods = {args.pred_name: pred,
               "rudy_v1": channels([2, 3]),
               "rudy_total": channels([8]),
               "feature_sum": channels([1, 5, 8, 9, 10, 11, 14])}
    del X

    res = dict(n_kept=n, n_eval=int(keep.sum()), fold=args.fold,
               definition="masked-mean blocks, keep blocks with >=half cells in-board; "
                          "per-board Pearson/hotspot-AUC(top10%) averaged over boards",
               resolutions={}, sensitivity_32={})
    per_board = {}  # (res, method) -> rows (eval subset order)
    for k, res_name in [(1, "128"), (2, "64"), (4, "32"), (8, "16")]:
        cnt = M.reshape(n, 128 // k, k, 128 // k, k).sum(axis=(2, 4)).astype(float) \
            if k > 1 else M.astype(float)
        sel = (cnt >= k * k / 2) if k > 1 else M
        lab_b = masked_pool(Y, M, cnt, k) if k > 1 else Y
        entry = dict(blocks_per_board=float(sel[keep].sum(axis=(1, 2)).mean()))
        for name, mp in methods.items():
            pb = masked_pool(mp, M, cnt, k) if k > 1 else mp
            brows = board_rows(pb[keep], lab_b[keep], sel[keep])
            per_board[(res_name, name)] = brows
            entry[name] = summarize(brows)
        # 胜率与配对差 (对 RUDY v1)
        u = per_board[(res_name, args.pred_name)]
        r = per_board[(res_name, "rudy_v1")]
        entry["win_rate_vs_rudy"] = dict(
            pearson=float(np.nanmean([a["pearson"] > b["pearson"]
                                      for a, b in zip(u, r)])),
            auc=float(np.nanmean([a["hotspot_auc"] > b["hotspot_auc"]
                                  for a, b in zip(u, r)])))
        diff = np.array([a["pearson"] - b["pearson"] for a, b in zip(u, r)])
        diff = diff[~np.isnan(diff)]
        rng = np.random.default_rng(SEED)
        boots = [rng.choice(diff, size=len(diff), replace=True).mean()
                 for _ in range(2000)]
        entry["pearson_diff_vs_rudy"] = dict(
            mean=float(diff.mean()),
            ci95=[float(np.percentile(boots, 2.5)),
                  float(np.percentile(boots, 97.5))])
        res["resolutions"][res_name] = entry
        print(res_name, {name: (round(entry[name]["pearson"]["mean"], 4),
                                round(entry[name]["hotspot_auc"]["mean"], 4))
                         for name in methods}, flush=True)

    # 32x32 口径敏感性
    k = 4
    cnt = M.reshape(n, 32, k, 32, k).sum(axis=(2, 4)).astype(float)
    lab_m = masked_pool(Y, M, cnt, k)
    lab_s = Y.reshape(n, 32, k, 32, k).mean(axis=(2, 4))
    variants = {
        "primary_masked_mean_half": (lab_m, cnt >= 8, True),
        "v2_quick_simple_mean_gt_half": (lab_s, cnt > 8, False),
        "all_blocks_incl_outside": (lab_s, np.ones_like(cnt, bool), False),
        "full_blocks_only": (lab_m, cnt >= 16, True),
        "masked_mean_any_inboard": (lab_m, cnt >= 1, True),
    }
    for vname, (lab_b, sel, masked) in variants.items():
        entry = dict(blocks_per_board=float(sel[keep].sum(axis=(1, 2)).mean()))
        for name in (args.pred_name, "rudy_v1"):
            mp = methods[name]
            pb = masked_pool(mp, M, cnt, k) if masked else \
                mp.reshape(n, 32, k, 32, k).mean(axis=(2, 4))
            entry[name] = summarize(board_rows(pb[keep], lab_b[keep], sel[keep]))
        res["sensitivity_32"][vname] = entry
        print("sens", vname,
              round(entry[args.pred_name]["pearson"]["mean"], 4),
              round(entry["rudy_v1"]["pearson"]["mean"], 4), flush=True)

    # 分折 (主口径 32 与 128, 仅全量评估时)
    if args.fold < 0:
        res["per_fold"] = {}
        for f in range(4):
            sel_f = fold == f
            pos = np.where(sel_f)[0]
            res["per_fold"][str(f)] = {
                rn: {name: float(np.nanmean(
                        [per_board[(rn, name)][i]["pearson"] for i in pos]))
                     for name in (args.pred_name, "rudy_v1")}
                for rn in ("128", "32")}

    json.dump(res, open(args.out, "w"), ensure_ascii=False, indent=1)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
