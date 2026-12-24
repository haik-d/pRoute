#!/usr/bin/env python3
"""预测层补强: 结构特征 + U-Net 重训存权重 + 扰动敏感 + 选择性风险复算.
口径沿用正式对照: fast success, 谱系分组折分(seed 20261224 同 make_folds),
splits.json 校准/测试不重切, 融合权重只在校准集拟合.
"""
import json, os, sys, math
import numpy as np
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
import calibration as cal
from run_formal_analysis import (fit_model, pred_model, design, make_folds,
                                 boot_delta, CORE4, LOGF, K)
from features_board import MODEL_FEATURES, _dist_to_boundary, _nn_distances
from dsn_features import parse_board, features as map_features, POWER_RE, blur3

OUT = os.path.join(HERE, "output_struct"); os.makedirs(OUT, exist_ok=True)
PITCH = 0.45

def load_jsonl(p):
    return [json.loads(l) for l in open(p)]

# ---------- 结构特征 (单 DSN) ----------
def struct_one(args):
    path, bid = args
    try:
        b = parse_board(path)
        ch, mask, grid, meta = map_features(b)
    except Exception as e:
        return bid, None, None, str(e)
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
    # 特征图降采样 64x64 存档 (U-Net 输入)
    small = ch.reshape(8, 64, 2, 64, 2).mean(axis=(2, 4)).astype(np.float16)
    return bid, f, small, None

def compute_struct(items, cache):
    if os.path.exists(cache):
        d = np.load(cache, allow_pickle=True)
        return d["feats"].item(), d["maps"].item()
    with Pool(4) as pool:
        res = pool.map(struct_one, items)
    feats, maps, bad = {}, {}, []
    for bid, f, m, err in res:
        if f is None:
            bad.append((bid, err)); continue
        feats[bid] = f; maps[bid] = m
    print("struct ok", len(feats), "bad", bad[:5], flush=True)
    np.savez_compressed(cache, feats=feats, maps=maps)
    return feats, maps

# ---------- U-Net ----------
def train_unet(Xtr, ytr, Xte_list, seed=0, epochs=45):
    import torch, torch.nn as nn, torch.nn.functional as F
    torch.set_num_threads(4); torch.manual_seed(seed); np.random.seed(seed)
    class Block(nn.Module):
        def __init__(s, a, b):
            super().__init__()
            s.c = nn.Sequential(nn.Conv2d(a, b, 3, padding=1), nn.GroupNorm(4, b), nn.SiLU(),
                                nn.Conv2d(b, b, 3, padding=1), nn.GroupNorm(4, b), nn.SiLU())
        def forward(s, x): return s.c(x)
    class UNet(nn.Module):
        def __init__(s, base=16):
            super().__init__()
            s.e1 = Block(8, base); s.e2 = Block(base, base*2); s.e3 = Block(base*2, base*4)
            s.pool = nn.MaxPool2d(2)
            s.up2 = nn.ConvTranspose2d(base*4, base*2, 2, stride=2)
            s.d2 = Block(base*4, base*2)
            s.up1 = nn.ConvTranspose2d(base*2, base, 2, stride=2)
            s.d1 = Block(base*2, base)
            s.seg = nn.Conv2d(base, 1, 1)
            s.head = nn.Sequential(nn.Linear(base*4 + 4, 32), nn.SiLU(), nn.Dropout(0.3), nn.Linear(32, 1))
        def forward(s, x):
            e1 = s.e1(x); e2 = s.e2(s.pool(e1)); e3 = s.e3(s.pool(e2))
            d2 = s.d2(torch.cat([s.up2(e3), e2], 1))
            d1 = s.d1(torch.cat([s.up1(d2), e1], 1))
            seg = s.seg(d1)[:, 0]
            # 板级分数: 拥塞图聚合 (p95/mean/max/topk) + 瓶颈 GAP
            flat = seg.reshape(len(seg), -1)
            agg = torch.stack([flat.mean(1), flat.max(1).values,
                               torch.topk(flat, 64, dim=1).values.mean(1),
                               (seg > 0).float().mean(dim=(1, 2))], 1)
            gap = e3.mean(dim=(2, 3))
            return s.head(torch.cat([gap, agg], 1))[:, 0], seg
    mu = Xtr.mean(axis=(0, 2, 3), keepdims=True); sd = Xtr.std(axis=(0, 2, 3), keepdims=True) + 1e-6
    def norm(X): return np.clip((X - mu) / sd, -6, 6).astype(np.float32)
    Xtr_n = norm(Xtr)
    model = UNet()
    opt = torch.optim.AdamW(model.parameters(), lr=1.5e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    Xt = torch.tensor(Xtr_n); yt = torch.tensor(ytr.astype(np.float32))
    n = len(Xt); rng = np.random.default_rng(seed)
    for ep in range(epochs):
        model.train(); perm = rng.permutation(n)
        for i in range(0, n, 16):
            idx = perm[i:i+16]
            xb, yb = Xt[idx].clone(), yt[idx]
            if rng.random() < 0.5: xb = torch.flip(xb, [3])
            if rng.random() < 0.5: xb = torch.flip(xb, [2])
            logit, seg = model(xb)
            loss = F.binary_cross_entropy_with_logits(logit, yb)
            opt.zero_grad(); loss.backward(); opt.step()
        sched.step()
    model.eval()
    outs = []
    with torch.no_grad():
        for X in Xte_list:
            Xn = norm(X); ps, segs = [], []
            for i in range(0, len(Xn), 32):
                logit, seg = model(torch.tensor(Xn[i:i+32]))
                ps.append(torch.sigmoid(logit).numpy()); segs.append(seg.numpy())
            outs.append((np.concatenate(ps), np.concatenate(segs)))
    return model, (mu, sd), outs

def main():
    feats = {r["board_id"]: r for r in load_jsonl(os.path.join(HERE, "output_formal/board_features_formal.jsonl"))}
    cand_feats = {r["board_id"]: r for r in load_jsonl(os.path.join(HERE, "output_formal/candidate_features.jsonl"))}
    labels = load_jsonl(os.path.join(HERE, "labels.jsonl"))
    cands = load_jsonl(os.path.join(HERE, "candidates.jsonl"))
    splits = json.load(open(os.path.join(HERE, "splits.json")))
    lab = {}
    for r in labels:
        lab.setdefault(f"{r['source']}__{r['board_id']}", {})[r["profile"]] = r
    keys = sorted(lab); kidx = {k: i for i, k in enumerate(keys)}
    group = [f"{lab[k]['fast']['source']}+{lab[k]['fast']['genealogy_group'].lower()}" for k in keys]
    y = np.array([1 if lab[k]["fast"].get("success") is True else 0 for k in keys])
    nparts = np.array([feats[k]["n_parts"] for k in keys])
    cand_rows = [(f"{c['source']}__{c['board_id']}", c["candidate"], c) for c in cands]
    cand_keys = [f"{bk}__{cand}" for bk, cand, _ in cand_rows]
    cand_owner = np.array([kidx[bk] for bk, _, _ in cand_rows])
    y_cand = np.array([1 if c.get("success") is True else 0 for _, _, c in cand_rows])

    items = [(os.path.join(HERE, "dsn", k + ".dsn"), k) for k in keys]
    sfeats, smaps = compute_struct(items, os.path.join(OUT, "struct_boards.npz"))
    citems = [(os.path.join(HERE, "dsn_candidates", ck + ".dsn"), ck) for ck in cand_keys]
    csfeats, csmaps = compute_struct(citems, os.path.join(OUT, "struct_cands.npz"))
    print("boards struct", len(sfeats), "/", len(keys), "cands", len(csfeats), "/", len(cand_keys), flush=True)
    # 合并特征
    for k in keys: feats[k].update(sfeats.get(k, {}))
    for ck in cand_keys: cand_feats[ck].update(csfeats.get(ck, {}))
    struct_cols = sorted(set().union(*[set(sfeats[k]) for k in keys if k in sfeats]))
    # 单特征 AUC (探索性, 明标)
    single = {}
    for c in struct_cols:
        v = np.array([feats[k].get(c, np.nan) for k in keys], float)
        if np.isnan(v).any(): continue
        a = cal.auc(v, y); single[c] = round(max(a, 1 - a), 3)
    single_sorted = sorted(single.items(), key=lambda t: -t[1])

    folds_list = make_folds(y, group)  # 50 重复同正式
    STRUCT = [c for c in struct_cols]
    LOGF.update([c for c in STRUCT if any(s in c for s in ("rudy", "pinrudy", "peak", "cross"))])
    MODELS = {
        "density_logreg": (["density_conn_per_cm2"], "logreg"),
        "gbm_full9": (MODEL_FEATURES, "gbm"),
        "logreg_full9": (MODEL_FEATURES, "logreg"),
        "logreg_struct": (STRUCT, "logreg"),
        "gbm_struct": (STRUCT, "gbm"),
        "logreg_full9_struct": (MODEL_FEATURES + STRUCT, "logreg"),
        "gbm_full9_struct": (MODEL_FEATURES + STRUCT, "gbm"),
        "logreg_density_struct": (["density_conn_per_cm2"] + STRUCT, "logreg"),
    }
    from run_formal_analysis import oof_predict
    oof, cand_oof = {}, {}
    for name, (cols, kind) in MODELS.items():
        X = design(feats, keys, cols)
        Xc = design(cand_feats, cand_keys, cols)
        p, aucs, e = oof_predict(X, y, folds_list, kind, extra_X=Xc, extra_owner=cand_owner)
        oof[name] = p; cand_oof[name] = e
        print(name, round(cal.auc(p, y), 3), flush=True)

    # U-Net: 第一重复折分 OOF (5 折) + 候选随板留出
    Xmap = np.stack([smaps[k].astype(np.float32) for k in keys])
    Xcmap = np.stack([csmaps[ck].astype(np.float32) for ck in cand_keys])
    folds = folds_list[0]
    p_unet = np.full(len(y), np.nan); p_unet_cand = np.full(len(cand_keys), np.nan)
    seg_agg = np.zeros((len(y), 4))
    for f in range(K):
        te, tr = folds == f, folds != f
        cmask = folds[cand_owner] == f
        model, normp, outs = train_unet(Xmap[tr], y[tr], [Xmap[te], Xcmap[cmask]], seed=20261224 + f)
        p_unet[te] = outs[0][0]; p_unet_cand[cmask] = outs[1][0]
        seg = outs[0][1]
        seg_agg[te] = np.stack([seg.mean(axis=(1, 2)), seg.max(axis=(1, 2)),
                                np.sort(seg.reshape(len(seg), -1), axis=1)[:, -64:].mean(1),
                                (seg > 0).mean(axis=(1, 2))], 1)
        import torch
        torch.save({"state_dict": model.state_dict(), "mu": normp[0], "sd": normp[1],
                    "fold": f, "arch": "UNet base16, 8ch 64x64, board head=gap+seg_agg"},
                   os.path.join(OUT, f"unet_fold{f}.pt"))
        np.savez(os.path.join(OUT, f"unet_fold{f}_pred.npz"), te=np.where(te)[0], p=outs[0][0],
                 cmask=np.where(cmask)[0], pc=outs[1][0])
        print("unet fold", f, "auc", round(cal.auc(p_unet[te], y[te]), 3), flush=True)
    oof["unet"] = p_unet; cand_oof["unet"] = p_unet_cand
    # 融合: 权重只在校准集 OOF 上拟合 (logit 堆叠), 测试集评估
    cal_keys, test_keys = splits["calibration"], splits["test"]
    cal_idx = np.array([kidx[k] for k in cal_keys]); test_idx = np.array([kidx[k] for k in test_keys])
    def logit(p): p = np.clip(p, 1e-4, 1 - 1e-4); return np.log(p / (1 - p))
    fusion = {}
    for combo in [("gbm_full9", "unet"), ("gbm_full9_struct", "unet"), ("gbm_full9", "gbm_struct")]:
        Zc = np.column_stack([logit(oof[m][cal_idx]) for m in combo])
        m_ = fit_model("logreg", Zc, y[cal_idx])
        Zall = np.column_stack([logit(oof[m]) for m in combo])
        fusion["+".join(combo)] = pred_model("logreg", m_, Zall)
        print("fusion", combo, "test auc", round(cal.auc(fusion["+".join(combo)][test_idx], y[test_idx]), 3), flush=True)

    # 指标汇总
    dens_p = oof["density_logreg"]
    surprise = (dens_p >= 0.3) & (dens_p <= 0.7)
    sub2060 = (nparts >= 20) & (nparts <= 60)
    res = {"single_feature_auc_exploratory": single_sorted,
           "n_struct_cols": len(STRUCT), "struct_cols": STRUCT, "models": {}}
    for name, p in list(oof.items()) + list(fusion.items()):
        _, dci = boot_delta(p, dens_p, y, n=1000)
        res["models"][name] = {
            "auc": round(cal.auc(p, y), 3),
            "gain_vs_density": round(cal.auc(p, y) - cal.auc(dens_p, y), 3),
            "gain_ci95": [round(v, 3) for v in dci],
            "surprise_auc": round(cal.auc(p[surprise], y[surprise]), 3),
            "surprise_gain": round(cal.auc(p[surprise], y[surprise]) - cal.auc(dens_p[surprise], y[surprise]), 3),
            "sub2060_auc": round(cal.auc(p[sub2060], y[sub2060]), 3),
            "sub2060_gain": round(cal.auc(p[sub2060], y[sub2060]) - cal.auc(dens_p[sub2060], y[sub2060]), 3),
            "test_auc": round(cal.auc(p[test_idx], y[test_idx]), 3),
            "cal_auc": round(cal.auc(p[cal_idx], y[cal_idx]), 3)}
    # 扰动敏感性: 池内成对一致性 + argmax (测试集板, OOF 概率)
    test_set = set(test_idx.tolist())
    res["perturbation"] = {}
    for name in ["gbm_full9", "gbm_full9_struct", "logreg_struct", "unet"]:
        pc = cand_oof[name]; pr = oof[name]
        pairs_ok = pairs_tot = 0; argmax_succ = []; sel = {"real": 0, "jitter": 0, "shrink92": 0}
        mean_p = {"real": [], "jitter": [], "shrink92": []}
        by_board = {}
        for i, (bk, cand, c) in enumerate(cand_rows):
            by_board.setdefault(kidx[bk], {})[cand] = (pc[i], y_cand[i])
        for bi in test_idx:
            pool = {"real": (pr[bi], y[bi])}; pool.update(by_board.get(bi, {}))
            for cand, (p, yy) in pool.items(): mean_p[cand].append(p)
            best = max(pool, key=lambda c: pool[c][0]); sel[best] += 1
            argmax_succ.append(pool[best][1])
            cands_l = list(pool.items())
            for a in range(len(cands_l)):
                for b_ in range(a + 1, len(cands_l)):
                    if cands_l[a][1][1] != cands_l[b_][1][1]:
                        pairs_tot += 1
                        if (cands_l[a][1][0] - cands_l[b_][1][0]) * (cands_l[a][1][1] - cands_l[b_][1][1]) > 0:
                            pairs_ok += 1
        res["perturbation"][name] = {
            "mean_p": {c: round(float(np.mean(v)), 3) for c, v in mean_p.items()},
            "pairwise_concordance": round(pairs_ok / pairs_tot, 3) if pairs_tot else None,
            "pairs": pairs_tot, "argmax_sel": sel,
            "argmax_success": round(float(np.mean(argmax_succ)), 3),
            "real_only_success": round(float(y[test_idx].mean()), 3)}
    # 特征级扰动区分: 真实 vs jitter 特征差方向一致性 (配对符号)
    res["feature_perturbation"] = {}
    for c in STRUCT:
        diffs = []
        for i, (bk, cand, cc) in enumerate(cand_rows):
            if cand == "jitter":
                diffs.append(cand_feats[cand_keys[i]].get(c, np.nan) - feats[bk].get(c, np.nan))
        diffs = np.array(diffs, float); diffs = diffs[np.isfinite(diffs)]
        if len(diffs):
            res["feature_perturbation"][c] = {
                "median_diff_jitter_minus_real": float(np.median(diffs)),
                "frac_positive": round(float(np.mean(diffs > 0)), 3)}
    # 选择性风险: 校准集定阈值, 测试集报; 全曲线最低风险
    res["selective_risk"] = {}
    for name in ["gbm_full9", "gbm_full9_struct", "logreg_full9_struct", "unet"] + list(fusion):
        p = (oof.get(name) if name in oof else fusion[name])
        curve = []
        for t in np.linspace(0.3, 0.95, 66):
            rec_cal = p[cal_idx] >= t
            rec_te = p[test_idx] >= t
            curve.append((float(t), int(rec_cal.sum()),
                          float(1 - y[cal_idx][rec_cal].mean()) if rec_cal.sum() else None,
                          int(rec_te.sum()),
                          float(1 - y[test_idx][rec_te].mean()) if rec_te.sum() else None))
        ok_cal = [c for c in curve if c[1] >= 10 and c[2] is not None and c[2] <= 0.10]
        best_te = min([c for c in curve if c[3] >= 10 and c[4] is not None],
                      key=lambda c: c[4], default=None)
        res["selective_risk"][name] = {
            "cal_threshold_for_risk10": ok_cal[0] if ok_cal else None,
            "test_best_risk_ge10rec": best_te,
            "curve_sample": curve[::13]}
    np.savez(os.path.join(OUT, "oof_struct.npz"), keys=keys, y=y,
             **{f"oof_{k}": v for k, v in oof.items()},
             **{f"cand_{k}": v for k, v in cand_oof.items()},
             **{f"fusion_{k}": v for k, v in fusion.items()}, seg_agg=seg_agg)
    with open(os.path.join(OUT, "struct_results.json"), "w") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, default=float)
    print(json.dumps(res["models"], ensure_ascii=False, indent=1))
    print(json.dumps(res["perturbation"], ensure_ascii=False, indent=1))
    print(json.dumps(res["selective_risk"], ensure_ascii=False, indent=1, default=float))
    print("single top", single_sorted[:12])

if __name__ == "__main__":
    main()
