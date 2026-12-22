#!/usr/bin/env python3
"""pRoute 布局段 U-Net 第二版: PCBench 全量 reference 标签.

数据: dsn_features_v2.py 产出 (X 15 通道 float16 memmap / Y / M / meta).
过滤: 标签覆盖率 >=0.35, wires>=20, pins>=20, comps>=5,
      label_mean>0.01, mask_frac>0.15 (口径见报告).
派生通道 (本脚本内算): 15 到最近引脚距离, 16 到最近器件距离 (EDT/16 截断).
评估: 按引脚数蛇形 4 折, 折外预测覆盖全部保留板; 逐板 Pearson / 热点 AUC
      (板内标签 top10%) 与 RUDY 基线 (v1 长+短) 及特征和基线对比.
训练: base16 U-Net (与 v1 同规模), batch16, 2 线程, OneCycle,
      目标 log1p(4*blur3(标签)), 热点权重 2, 损失 = 掩码 MSE + 0.5*(1-逐板相关),
      EMA 0.998, 测试 8 二面体 TTA.

用法: PYTHONPATH=<torch路径> python3 train_layout_unet_v2.py \
        <特征前缀> <结果.json> [--epochs 36] [--folds 4] [--eval-every 0]
"""
import argparse, json, math, os, sys, time
import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
except ImportError:
    sys.exit("需要 PyTorch (CPU 版即可)")

torch.set_num_threads(2)
SEED = 20261222
BATCH, LR, BASE = 16, 2.5e-3, 16
LOG_CH = [0, 1, 2, 3, 5, 6, 8, 9, 10, 11, 14]
NCH = 17


def pearson(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else float("nan")


def auc(score, y):
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score), float)
    s = score[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2
        i = j + 1
    P, N = int(y.sum()), len(y) - int(y.sum())
    return float((ranks[y == 1].sum() - P * (P - 1) / 2) / (P * N))


def board_metrics(pred, Y, M):
    rows = []
    for i in range(len(Y)):
        y, p = Y[i][M[i]], pred[i][M[i]]
        k = max(int(round(0.10 * len(y))), 1)
        hot = np.zeros(len(y), int)
        hot[np.argpartition(-y, k - 1)[:k]] = 1
        rows.append(dict(pearson=pearson(p, y), hotspot_auc=auc(p, hot),
                         mae=float(np.abs(p - y).mean())))
    return rows


def summarize(rows):
    return {k: dict(mean=float(np.nanmean([r[k] for r in rows])),
                    median=float(np.nanmedian([r[k] for r in rows])),
                    p10=float(np.nanpercentile([r[k] for r in rows], 10)),
                    p90=float(np.nanpercentile([r[k] for r in rows], 90)),
                    min=float(np.nanmin([r[k] for r in rows])),
                    max=float(np.nanmax([r[k] for r in rows])))
            for k in rows[0]}


class Block(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU(),
            nn.Conv2d(cout, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU())

    def forward(self, x):
        return self.net(x)


class UNet(nn.Module):
    def __init__(self, base=BASE, cin=NCH):
        super().__init__()
        b = base
        self.e1, self.e2, self.e3 = Block(cin, b), Block(b, 2 * b), Block(2 * b, 4 * b)
        self.mid = Block(4 * b, 4 * b)
        self.d3, self.d2, self.d1 = Block(8 * b, 2 * b), Block(4 * b, b), Block(2 * b, b)
        self.head = nn.Conv2d(b, 1, 1)

    def forward(self, x):
        e1 = self.e1(x)
        e2 = self.e2(F.max_pool2d(e1, 2))
        e3 = self.e3(F.max_pool2d(e2, 2))
        m = self.mid(F.max_pool2d(e3, 2))
        d3 = self.d3(torch.cat([F.interpolate(m, scale_factor=2, mode="nearest"), e3], 1))
        d2 = self.d2(torch.cat([F.interpolate(d3, scale_factor=2, mode="nearest"), e2], 1))
        d1 = self.d1(torch.cat([F.interpolate(d2, scale_factor=2, mode="nearest"), e1], 1))
        return self.head(d1)[:, 0]


def blur3(img):
    k = np.array([1., 2., 1.], np.float32) / 4
    p = np.pad(img, ((0, 0), (1, 1), (1, 1)), mode="edge")
    tmp = k[0] * p[:, :, :-2] + k[1] * p[:, :, 1:-1] + k[2] * p[:, :, 2:]
    return k[0] * tmp[:, :-2] + k[1] * tmp[:, 1:-1] + k[2] * tmp[:, 2:]


class Data:
    def __init__(self, prefix):
        self.X = np.load(prefix + "_X.npy", mmap_mode="r")   # float16 N15HW
        self.Yall = np.load(prefix + "_Y.npy", mmap_mode="r")
        self.Mall = np.load(prefix + "_M.npy", mmap_mode="r")
        d = json.load(open(prefix + "_meta.json"))
        order, metas = d["order"], d["metas"]
        idx = {n: i for i, n in enumerate(order)}
        self.n_total = len(order)
        self.metas = [m for m in metas
                      if m["coverage"] >= 0.35 and m["wires"] >= 20
                      and m["pins"] >= 20 and m["comps"] >= 5
                      and m["label_mean"] > 0.01 and m["mask_frac"] > 0.15]
        self.rows = np.array([idx[m["board"]] for m in self.metas])
        n = len(self.metas)
        print(f"boards total {self.n_total} kept {n}", flush=True)
        self.Y = np.asarray(self.Yall[self.rows], np.float32)
        self.M = np.asarray(self.Mall[self.rows])
        # 派生距离通道
        from scipy.ndimage import distance_transform_edt
        dist = np.zeros((n, 2, 128, 128), np.float16)
        for j, r in enumerate(self.rows):
            xj = np.asarray(self.X[r], np.float32)
            dist[j, 0] = np.minimum(distance_transform_edt(xj[1] <= 0.05) / 16, 1)
            dist[j, 1] = np.minimum(distance_transform_edt(xj[0] <= 0) / 16, 1)
            dist[j][:, ~self.M[j]] = 0
        self.dist = dist
        self.target = np.log1p(4 * blur3(self.Y)).astype(np.float32)
        self.W = np.ones_like(self.Y, np.float16)
        for i in range(n):
            y = self.Y[i][self.M[i]]
            self.W[i][self.Y[i] >= np.percentile(y, 90)] = 2.0

    def batch_x(self, js, mu, sd):
        rows = self.rows[js]
        x = np.concatenate([np.asarray(self.X[rows], np.float32),
                            self.dist[js].astype(np.float32)], axis=1)
        for c in LOG_CH:
            x[:, c] = np.log1p(np.maximum(x[:, c], 0))
        x = (x - mu[None, :, None, None]) / sd[None, :, None, None]
        return torch.tensor(x)

    def stats(self, tr, rng):
        sub = rng.choice(tr, size=min(160, len(tr)), replace=False)
        rows = self.rows[sub]
        x = np.concatenate([np.asarray(self.X[rows], np.float32),
                            self.dist[sub].astype(np.float32)], axis=1)
        for c in LOG_CH:
            x[:, c] = np.log1p(np.maximum(x[:, c], 0))
        m = self.M[sub]
        mu = np.stack([x[:, c][m].mean() for c in range(NCH)])
        sd = np.stack([x[:, c][m].std() + 1e-6 for c in range(NCH)])
        return mu.astype(np.float32), sd.astype(np.float32)


def dihedral_t(x, ks):
    """x: (B,C,H,W) 或 (B,H,W); ks: 每样本 0..7. 分组变换."""
    out = torch.empty_like(x)
    for k in range(8):
        sel = [i for i in range(len(ks)) if ks[i] == k]
        if not sel:
            continue
        t = x[sel]
        if k & 1:
            t = torch.flip(t, dims=[-1])
        r = k >> 1
        if r:
            t = torch.rot90(t, r, dims=[-2, -1])
        out[sel] = t.contiguous()
    return out


def predict(model, data, js, mu, sd, tta=True):
    model.eval()
    pred = np.zeros((len(js), 128, 128), np.float32)
    with torch.no_grad():
        for s in range(0, len(js), 32):
            chunk = js[s:s + 32]
            x = data.batch_x(chunk, mu, sd)
            if not tta:
                pred[s:s + len(chunk)] = model(x).numpy()
                continue
            acc = torch.zeros(len(chunk), 128, 128)
            for k in range(8):
                ks = [k] * len(chunk)
                p = model(dihedral_t(x, ks))
                # 逆变换: 先逆旋转再逆翻转
                r = k >> 1
                if r:
                    p = torch.rot90(p, -r, dims=[-2, -1])
                if k & 1:
                    p = torch.flip(p, dims=[-1])
                acc += p
            pred[s:s + len(chunk)] = (acc / 8).numpy()
    return np.expm1(np.maximum(pred, 0)) / 4.0


def train_fold(data, tr, te, epochs, eval_every=0, seed=SEED):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    mu, sd = data.stats(tr, rng)
    model = UNet()
    ema = UNet()
    ema.load_state_dict(model.state_dict())
    for p in ema.parameters():
        p.requires_grad_(False)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    steps = epochs * math.ceil(len(tr) / BATCH)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, LR, total_steps=steps,
                                                pct_start=0.1)
    t0 = time.time()
    for ep in range(epochs):
        model.train()
        order = rng.permutation(tr)
        tot, nb = 0.0, 0
        for s in range(0, len(order), BATCH):
            js = order[s:s + BATCH]
            ks = rng.integers(0, 8, size=len(js)).tolist()
            x = dihedral_t(data.batch_x(js, mu, sd), ks)
            y = dihedral_t(torch.tensor(data.target[js]), ks)
            w = dihedral_t(torch.tensor(data.W[js].astype(np.float32)), ks)
            m = dihedral_t(torch.tensor(data.M[js].astype(np.float32)), ks)
            pred = model(x)
            mse = (w * m * (pred - y) ** 2).sum() / (w * m).sum()
            # 逐板掩码相关损失
            mf = m.flatten(1); pf = pred.flatten(1); yf = y.flatten(1)
            cnt = mf.sum(1).clamp(min=1)
            pm = (pf * mf).sum(1) / cnt; ym = (yf * mf).sum(1) / cnt
            pc = (pf - pm[:, None]) * mf; yc = (yf - ym[:, None]) * mf
            corr = (pc * yc).sum(1) / (pc.norm(dim=1) * yc.norm(dim=1) + 1e-8)
            loss = mse + 0.5 * (1 - corr).mean()
            opt.zero_grad(); loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step()
            with torch.no_grad():
                for pe, pm_ in zip(ema.parameters(), model.parameters()):
                    pe.mul_(0.998).add_(pm_, alpha=0.002)
                for be, bm in zip(ema.buffers(), model.buffers()):
                    be.copy_(bm)
            tot += float(loss.detach()); nb += 1
        msg = f"  ep {ep+1}/{epochs} loss {tot/nb:.4f} {time.time()-t0:.0f}s"
        if eval_every and (ep + 1) % eval_every == 0 and ep + 1 < epochs:
            p = predict(ema, data, te, mu, sd, tta=False)
            rows = board_metrics(p, data.Y[te], data.M[te])
            msg += (f" | test(EMA,noTTA) r={np.mean([r['pearson'] for r in rows]):.3f}"
                    f" auc={np.mean([r['hotspot_auc'] for r in rows]):.3f}")
        print(msg, flush=True)
    pred = predict(ema, data, te, mu, sd, tta=True)
    return pred, ema, mu, sd, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix"); ap.add_argument("out")
    ap.add_argument("--epochs", type=int, default=36)
    ap.add_argument("--folds", type=int, default=4)
    ap.add_argument("--only-folds", default="",
                    help="逗号分隔折号, 如 2,3; 续跑时加载已有 _oof.npy")
    ap.add_argument("--eval-every", type=int, default=0)
    args = ap.parse_args()

    data = Data(args.prefix)
    n = len(data.metas)
    order = np.argsort([-m["pins"] for m in data.metas])
    folds = [[] for _ in range(4)]
    for j, i in enumerate(order):
        folds[j % 4 if (j // 4) % 2 == 0 else 3 - j % 4].append(int(i))
    print("fold sizes", [len(f) for f in folds], flush=True)

    oof = np.full((n, 128, 128), np.nan, np.float32)
    oof_path = args.out.replace(".json", "_oof.npy")
    run_folds = ([int(x) for x in args.only_folds.split(",")]
                 if args.only_folds else list(range(args.folds)))
    if args.only_folds and os.path.exists(oof_path):
        prev = np.load(oof_path).astype(np.float32)
        assert prev.shape == oof.shape
        oof = prev
        print(f"resumed oof: {(~np.isnan(oof[:,0,0])).sum()} boards done",
              flush=True)
    fold_info = []
    last = None
    for f in run_folds:
        te = np.array(folds[f])
        tr = np.array([i for i in range(n) if i not in set(folds[f])])
        print(f"fold {f}: train {len(tr)} test {len(te)}", flush=True)
        pred, model, mu, sd, secs = train_fold(
            data, tr, te, args.epochs, args.eval_every, seed=SEED + f)
        oof[te] = pred
        rows = board_metrics(pred, data.Y[te], data.M[te])
        info = dict(fold=f, n_test=len(te), train_seconds=round(secs),
                    pearson_mean=float(np.mean([r["pearson"] for r in rows])),
                    auc_mean=float(np.mean([r["hotspot_auc"] for r in rows])))
        fold_info.append(info)
        print("fold done", info, flush=True)
        last = (model, mu, sd)
        np.save(args.out.replace(".json", "_oof.npy"), oof.astype(np.float16))

    done = ~np.isnan(oof[:, 0, 0])
    # 基线 (同一批折外板)
    def baseline(chs):
        s = np.zeros((n, 128, 128), np.float32)
        for j in range(n):
            xj = np.asarray(data.X[data.rows[j]], np.float32)
            s[j] = xj[chs].sum(0)
        return s
    baselines = {}
    for name, chs in [("rudy_v1", [2, 3]), ("rudy_total", [8]),
                      ("mst_L", [9]), ("feature_sum", [1, 5, 8, 9, 10, 11, 14])]:
        b = baseline(chs)
        baselines[name] = summarize(board_metrics(b[done], data.Y[done], data.M[done]))
    unet_rows = board_metrics(oof[done], data.Y[done], data.M[done])
    rudy_rows = board_metrics(baseline([2, 3])[done], data.Y[done], data.M[done])

    # 推理时延: 单板 batch1, 2 线程, EMA 模型, 无 TTA / 8-TTA
    model, mu, sd = last
    model.eval()
    x1 = data.batch_x(np.array([0]), mu, sd)
    lat = {}
    with torch.no_grad():
        for _ in range(3):
            model(x1)
        t0 = time.time()
        for _ in range(30):
            model(x1)
        lat["single_ms"] = round((time.time() - t0) / 30 * 1000)
        t0 = time.time()
        for _ in range(5):
            for k in range(8):
                model(dihedral_t(x1, [k]))
        lat["tta8_ms"] = round((time.time() - t0) / 5 * 1000)

    kept_idx = np.where(done)[0]
    res = dict(
        n_total=data.n_total, n_kept=n, n_oof=int(done.sum()),
        epochs=args.epochs, folds_run=args.folds,
        params=sum(p.numel() for p in model.parameters()),
        fold_info=fold_info, latency=lat,
        unet=summarize(unet_rows), baselines=baselines,
        win_rate_vs_rudy=dict(
            pearson=float(np.mean([u["pearson"] > r["pearson"]
                                   for u, r in zip(unet_rows, rudy_rows)])),
            auc=float(np.mean([u["hotspot_auc"] > r["hotspot_auc"]
                               for u, r in zip(unet_rows, rudy_rows)]))),
        per_board=[dict(board=data.metas[i]["board"],
                        pins=data.metas[i]["pins"], layers=data.metas[i]["layers"],
                        coverage=data.metas[i]["coverage"],
                        unet=unet_rows[j], rudy=rudy_rows[j])
                   for j, i in enumerate(kept_idx)],
    )
    json.dump(res, open(args.out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in
                      ("n_total", "n_kept", "n_oof", "params", "latency",
                       "unet", "baselines", "win_rate_vs_rudy")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
