#!/usr/bin/env python3
"""pRoute 布局段 U-Net 第三版: base32 + net class 线宽加权通道, 单折.

与 v2 的差别 (其余口径不变: 同数据过滤/同蛇形分折/同目标与损失):
  - 模型 base16 -> base32 (参数约 0.21M -> 0.85M);
  - 输入 17 -> 20 通道: 新增 netclass_features.py 的 3 通道
    (线宽加权 MST / 线宽加权 RUDY / 占用加权 MST), 派生距离通道顺延;
  - 训练调优: batch16->8 (内存), lr 2.5e-3->1.8e-3, EMA 0.998->0.999
    (步数翻倍后保持约 10 epoch 的平均窗), channels_last;
  - 只跑 1 折 (默认 fold 0, 测 254 块/训 762 块), CPU 时间控制:
    base32 单折约 v2 单折的 3-4 倍, 4 折不划算. 结论只按单折口径报,
    与 v2 同折数字对比, 不冒充全量折外.
  - 每 eval_every 个 epoch 存完整断点 (模型/EMA/优化器/调度器/RNG),
    --resume 可续跑 (VM 重启不丢进度). 终点固定为最后一个 epoch,
    中途评估只记曲线, 不做选点 (避免在测试折上挑模型).

用法: PYTHONPATH=<torch路径> python3 train_layout_unet_v3.py \
        <v2特征前缀> <结果.json> --nc-prefix <netclass前缀> \
        [--fold 0] [--epochs 40] [--base 32] [--ckpt <断点.pt>] [--resume]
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
try:
    torch.set_num_interop_threads(1)
except RuntimeError:
    pass
SEED = 20261222
BATCH, LR, BASE = 8, 1.8e-3, 32
EMA_DECAY = 0.999
# 通道布局: 0-14 v2 特征, 15-17 net class, 18-19 派生距离
LOG_CH = [0, 1, 2, 3, 5, 6, 8, 9, 10, 11, 14, 15, 16, 17]
NCH = 20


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
    def __init__(self, prefix, nc_prefix):
        self.X = np.load(prefix + "_X.npy", mmap_mode="r")   # float16 N15HW
        self.NC = np.load(nc_prefix + "_X.npy", mmap_mode="r")  # float16 N3HW
        self.Yall = np.load(prefix + "_Y.npy", mmap_mode="r")
        self.Mall = np.load(prefix + "_M.npy", mmap_mode="r")
        d = json.load(open(prefix + "_meta.json"))
        nc_order = json.load(open(nc_prefix + "_meta.json"))["order"]
        assert nc_order == d["order"], "netclass 行序与 v2 不一致"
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
                            np.asarray(self.NC[rows], np.float32),
                            self.dist[js].astype(np.float32)], axis=1)
        for c in LOG_CH:
            x[:, c] = np.log1p(np.maximum(x[:, c], 0))
        x = (x - mu[None, :, None, None]) / sd[None, :, None, None]
        return torch.tensor(x)

    def stats(self, tr, rng):
        sub = rng.choice(tr, size=min(96, len(tr)), replace=False)
        rows = self.rows[sub]
        x = np.concatenate([np.asarray(self.X[rows], np.float32),
                            np.asarray(self.NC[rows], np.float32),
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
            x = data.batch_x(chunk, mu, sd).to(
                memory_format=torch.channels_last)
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


def train_fold(data, tr, te, epochs, eval_every=10, seed=SEED,
               ckpt_path="", resume=False):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    mu, sd = data.stats(tr, rng)
    model = UNet().to(memory_format=torch.channels_last)
    ema = UNet().to(memory_format=torch.channels_last)
    ema.load_state_dict(model.state_dict())
    for p in ema.parameters():
        p.requires_grad_(False)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    steps = epochs * math.ceil(len(tr) / BATCH)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, LR, total_steps=steps,
                                                pct_start=0.1)
    start_ep, curve, elapsed0 = 0, [], 0.0
    if resume and ckpt_path and os.path.exists(ckpt_path):
        ck = torch.load(ckpt_path, weights_only=False)
        model.load_state_dict(ck["model"]); ema.load_state_dict(ck["ema"])
        opt.load_state_dict(ck["opt"]); sched.load_state_dict(ck["sched"])
        rng.bit_generator.state = ck["rng_state"]
        torch.set_rng_state(ck["torch_rng"])
        mu, sd = ck["mu"], ck["sd"]
        start_ep, curve, elapsed0 = ck["epoch"], ck["curve"], ck["elapsed"]
        print(f"resumed from epoch {start_ep}", flush=True)
    t0 = time.time()
    for ep in range(start_ep, epochs):
        model.train()
        order = rng.permutation(tr)
        tot, nb = 0.0, 0
        for s in range(0, len(order), BATCH):
            js = order[s:s + BATCH]
            ks = rng.integers(0, 8, size=len(js)).tolist()
            x = dihedral_t(data.batch_x(js, mu, sd), ks)
            x = x.to(memory_format=torch.channels_last)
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
                    pe.mul_(EMA_DECAY).add_(pm_, alpha=1 - EMA_DECAY)
                for be, bm in zip(ema.buffers(), model.buffers()):
                    be.copy_(bm)
            tot += float(loss.detach()); nb += 1
        msg = (f"  ep {ep+1}/{epochs} loss {tot/nb:.4f} "
               f"{elapsed0 + time.time()-t0:.0f}s")
        if eval_every and (ep + 1) % eval_every == 0:
            p = predict(ema, data, te, mu, sd, tta=False)
            rows = board_metrics(p, data.Y[te], data.M[te])
            r_mean = float(np.mean([r["pearson"] for r in rows]))
            a_mean = float(np.mean([r["hotspot_auc"] for r in rows]))
            curve.append(dict(epoch=ep + 1, pearson_no_tta=r_mean,
                              auc_no_tta=a_mean))
            msg += f" | test(EMA,noTTA) r={r_mean:.3f} auc={a_mean:.3f}"
            if ckpt_path:
                torch.save(dict(model=model.state_dict(),
                                ema=ema.state_dict(), opt=opt.state_dict(),
                                sched=sched.state_dict(),
                                rng_state=rng.bit_generator.state,
                                torch_rng=torch.get_rng_state(),
                                mu=mu, sd=sd, epoch=ep + 1, curve=curve,
                                elapsed=elapsed0 + time.time() - t0),
                           ckpt_path)
        print(msg, flush=True)
    pred = predict(ema, data, te, mu, sd, tta=True)
    return pred, ema, mu, sd, elapsed0 + time.time() - t0, curve



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix"); ap.add_argument("out")
    ap.add_argument("--nc-prefix", required=True)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--fold", type=int, default=0,
                    help="只跑这一折 (单折口径, 与 v2 同折对比)")
    ap.add_argument("--eval-every", type=int, default=10)
    ap.add_argument("--ckpt", default="", help="断点路径 (本地, 不入仓)")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    data = Data(args.prefix, args.nc_prefix)
    n = len(data.metas)
    order = np.argsort([-m["pins"] for m in data.metas])
    folds = [[] for _ in range(4)]
    for j, i in enumerate(order):
        folds[j % 4 if (j // 4) % 2 == 0 else 3 - j % 4].append(int(i))
    print("fold sizes", [len(f) for f in folds], flush=True)

    f = args.fold
    te = np.array(folds[f])
    tr = np.array([i for i in range(n) if i not in set(folds[f])])
    print(f"fold {f}: train {len(tr)} test {len(te)} base {BASE} "
          f"batch {BATCH} lr {LR} ema {EMA_DECAY}", flush=True)
    pred, model, mu, sd, secs, curve = train_fold(
        data, tr, te, args.epochs, args.eval_every, seed=SEED + f,
        ckpt_path=args.ckpt, resume=args.resume)

    # 预测图存全尺寸 (仅本折有值, 其余 0), 供 eval_coarse_grid --fold 用
    full = np.zeros((n, 128, 128), np.float16)
    full[te] = pred.astype(np.float16)
    pred_path = args.out.replace(".json", "_pred.npy")
    np.save(pred_path, full)

    def baseline(chs):
        s = np.zeros((len(te), 128, 128), np.float32)
        for j, i in enumerate(te):
            xj = np.asarray(data.X[data.rows[i]], np.float32)
            s[j] = xj[chs].sum(0)
        return s
    baselines = {}
    for name, chs in [("rudy_v1", [2, 3]), ("rudy_total", [8]),
                      ("feature_sum", [1, 5, 8, 9, 10, 11, 14])]:
        baselines[name] = summarize(
            board_metrics(baseline(chs), data.Y[te], data.M[te]))
    # net class 通道单独的同口径数字 (看特征本身强度)
    nc_rows = {}
    for ci, name in enumerate(["nc_mst_width", "nc_rudy_width", "nc_mst_occ"]):
        s = np.asarray(data.NC[data.rows[te]][:, ci], np.float32)
        nc_rows[name] = summarize(board_metrics(s, data.Y[te], data.M[te]))
    unet_rows = board_metrics(pred, data.Y[te], data.M[te])
    rudy_rows = board_metrics(baseline([2, 3]), data.Y[te], data.M[te])

    # 推理时延: 单板 batch1, 2 线程, EMA 模型, 无 TTA / 8-TTA
    model.eval()
    x1 = data.batch_x(np.array([0]), mu, sd).to(
        memory_format=torch.channels_last)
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

    res = dict(
        n_total=data.n_total, n_kept=n, fold=f, n_test=len(te),
        n_train=len(tr), epochs=args.epochs, base=BASE, batch=BATCH,
        lr=LR, ema_decay=EMA_DECAY, input_channels=NCH,
        params=sum(p.numel() for p in model.parameters()),
        train_seconds=round(secs), curve=curve, latency=lat,
        unet=summarize(unet_rows), baselines=baselines,
        netclass_channels=nc_rows,
        win_rate_vs_rudy=dict(
            pearson=float(np.mean([u["pearson"] > r["pearson"]
                                   for u, r in zip(unet_rows, rudy_rows)])),
            auc=float(np.mean([u["hotspot_auc"] > r["hotspot_auc"]
                               for u, r in zip(unet_rows, rudy_rows)]))),
        per_board=[dict(board=data.metas[i]["board"],
                        pins=data.metas[i]["pins"],
                        layers=data.metas[i]["layers"],
                        coverage=data.metas[i]["coverage"],
                        unet=unet_rows[j], rudy=rudy_rows[j])
                   for j, i in enumerate(te)],
    )
    json.dump(res, open(args.out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in
                      ("n_kept", "fold", "n_test", "params", "train_seconds",
                       "curve", "latency", "unet", "baselines",
                       "netclass_channels", "win_rate_vs_rudy")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
