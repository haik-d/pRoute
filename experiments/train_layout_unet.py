#!/usr/bin/env python3
"""pRoute 布局段 U-Net 第一版: 128x128x8 -> 拥塞图 (铜皮密度).

数据: dsn_features.py 产出的 npz (X 8通道 / Y 标签 / M 板内掩码 / meta).
评估: 按板分组 4 折交叉验证 (折外预测覆盖全部板), 与 RUDY 基线
(长线+短线通道和) 对比 Pearson 与热点 AUC (板内标签 top10% 格为热点).
小样本 (12 块板) 只验证管线与量级, 不是可上线模型.

用法: PYTHONPATH=<torch路径> python3 train_layout_unet.py layout128.npz results.json
"""
import json, math, sys, time
import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
except ImportError:
    sys.exit("需要 PyTorch (CPU 版即可): pip install torch --index-url "
             "https://download.pytorch.org/whl/cpu")

torch.set_num_threads(2)
SEED = 20261222
EPOCHS, BATCH, LR, BASE = 40, 8, 2e-3, 16
LOG_CH = [0, 1, 2, 3, 5, 6]  # 密度类通道 log1p; 4 禁布 / 7 容量原样

# ---------- 指标 (numpy, 无 sklearn 依赖) ----------
def pearson(a, b):
    a, b = a - a.mean(), b - b.mean()
    d = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 0 else float("nan")

def auc(score, y):
    """秩 AUC, 并列取平均秩."""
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
        hot[np.argpartition(-y, k - 1)[:k]] = 1  # 板内 top10% 热点
        rows.append(dict(pearson=pearson(p, y), hotspot_auc=auc(p, hot),
                         mae=float(np.abs(p - y).mean())))
    return rows

def summarize(rows):
    return {k: dict(mean=float(np.mean([r[k] for r in rows])),
                    min=float(np.min([r[k] for r in rows])),
                    max=float(np.max([r[k] for r in rows])))
            for k in rows[0]}

# ---------- U-Net (~0.25M 参数) ----------
class Block(nn.Module):
    def __init__(self, cin, cout):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU(),
            nn.Conv2d(cout, cout, 3, padding=1), nn.GroupNorm(4, cout), nn.SiLU())
    def forward(self, x):
        return self.net(x)

class UNet(nn.Module):
    def __init__(self, base=BASE):
        super().__init__()
        b = base
        self.e1, self.e2, self.e3 = Block(8, b), Block(b, 2 * b), Block(2 * b, 4 * b)
        self.mid = Block(4 * b, 4 * b)
        self.d3, self.d2, self.d1 = Block(8 * b, 2 * b), Block(4 * b, b), Block(2 * b, b)
        self.head = nn.Conv2d(b, 1, 1)
    def forward(self, x):
        e1 = self.e1(x)                                   # 128
        e2 = self.e2(F.max_pool2d(e1, 2))                 # 64
        e3 = self.e3(F.max_pool2d(e2, 2))                 # 32
        m = self.mid(F.max_pool2d(e3, 2))                 # 16
        d3 = self.d3(torch.cat([F.interpolate(m, scale_factor=2, mode="nearest"), e3], 1))
        d2 = self.d2(torch.cat([F.interpolate(d3, scale_factor=2, mode="nearest"), e2], 1))
        d1 = self.d1(torch.cat([F.interpolate(d2, scale_factor=2, mode="nearest"), e1], 1))
        return self.head(d1)[:, 0]

# ---------- 数据 ----------
def prep(X):
    X = X.copy()
    for c in LOG_CH:
        X[:, c] = np.log1p(np.maximum(X[:, c], 0))
    return X

def dihedral(x, y, m, k):
    """k in 0..7: 旋转+翻转 (x: C,H,W)."""
    if k & 1:
        x, y, m = x[:, :, ::-1], y[:, ::-1], m[:, ::-1]
    r = k >> 1
    if r:
        x, y, m = np.rot90(x, r, (1, 2)), np.rot90(y, r), np.rot90(m, r)
    return np.ascontiguousarray(x), np.ascontiguousarray(y), np.ascontiguousarray(m)

def train_fold(X, Yt, W, M, tr, te, epochs=EPOCHS):
    torch.manual_seed(SEED)
    rng = np.random.default_rng(SEED)
    mu = np.stack([X[tr][:, c][M[tr] > 0].mean() for c in range(8)])
    sd = np.stack([X[tr][:, c][M[tr] > 0].std() + 1e-6 for c in range(8)])
    Xn = ((X - mu[None, :, None, None]) / sd[None, :, None, None]).astype(np.float32)
    model = UNet()
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    steps_per_epoch = math.ceil(len(tr) * 16 / BATCH)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, LR, total_steps=epochs * steps_per_epoch)
    for ep in range(epochs):
        model.train()
        idx = rng.choice(tr, size=len(tr) * 16)
        ks = rng.integers(0, 8, size=len(idx))
        for s in range(0, len(idx), BATCH):
            xb, yb, wb, mb = [], [], [], []
            for i, k in zip(idx[s:s + BATCH], ks[s:s + BATCH]):
                a, b, c = dihedral(Xn[i], Yt[i], M[i], int(k))
                _, w, _ = dihedral(Xn[i], W[i], M[i], int(k))
                xb.append(a); yb.append(b); wb.append(w); mb.append(c)
            xb = torch.tensor(np.stack(xb)); yb = torch.tensor(np.stack(yb))
            wb = torch.tensor(np.stack(wb)); mb = torch.tensor(np.stack(mb))
            pred = model(xb)
            loss = (wb * mb * (pred - yb) ** 2).sum() / (wb * mb).sum()
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
    model.eval()
    with torch.no_grad():
        # 测试时 4 个旋转 TTA 平均 (逆变换后)
        pred = np.zeros((len(te), 128, 128), np.float32)
        for j, i in enumerate(te):
            acc = np.zeros((128, 128), np.float32)
            for r in range(4):
                a, _, _ = dihedral(Xn[i], Yt[i], M[i], r << 1)
                p = model(torch.tensor(a[None]))[0].numpy()
                acc += np.rot90(p, -r)
            pred[j] = acc / 4
    return np.expm1(np.maximum(pred, 0)) / 4.0, sum(p.numel() for p in model.parameters())

def main():
    npz, out = sys.argv[1], sys.argv[2]
    d = np.load(npz)
    X, Y, M = prep(d["X"].astype(np.float32)), d["Y"].astype(np.float32), d["M"].astype(np.float32)
    meta = json.loads(str(d["meta"]))
    n = len(Y)
    Yt = np.log1p(4 * Y)                                # 训练目标
    W = np.ones_like(Y)                                 # 热点格加权
    for i in range(n):
        y = Y[i][M[i] > 0]
        W[i][Y[i] >= np.percentile(y, 90)] = 3.0
    # 分组 4 折: 按引脚数蛇形分配, 保证每折大小板混合
    order = np.argsort([-m["pins"] for m in meta])
    folds = [[] for _ in range(4)]
    for j, i in enumerate(order):
        folds[j % 4 if (j // 4) % 2 == 0 else 3 - j % 4].append(int(i))
    print("folds:", [[meta[i]["board"] for i in f] for f in folds], flush=True)
    oof = np.zeros_like(Y)
    t0 = time.time(); nparam = None
    for f, te in enumerate(folds):
        tr = [i for i in range(n) if i not in te]
        pred, nparam = train_fold(X, Yt, W, M, tr, te)
        oof[te] = pred
        print(f"fold {f} done {time.time()-t0:.0f}s", flush=True)
    rudy = d["X"][:, 2] + d["X"][:, 3]
    pin = d["X"][:, 1]
    res = dict(
        n_boards=n, params=nparam, epochs=EPOCHS, folds=[[meta[i]["board"] for i in f] for f in folds],
        train_seconds=round(time.time() - t0),
        unet=summarize(board_metrics(oof, Y, M > 0)),
        rudy=summarize(board_metrics(rudy, Y, M > 0)),
        pin_density=summarize(board_metrics(pin, Y, M > 0)),
        per_board=[dict(board=meta[i]["board"],
                        unet=board_metrics(oof[i:i+1], Y[i:i+1], M[i:i+1] > 0)[0],
                        rudy=board_metrics(rudy[i:i+1], Y[i:i+1], M[i:i+1] > 0)[0])
                   for i in range(n)],
    )
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    np.savez_compressed(out.replace(".json", "_oof.npz"), oof=oof)
    print(json.dumps({k: res[k] for k in ("params", "train_seconds", "unet", "rudy", "pin_density")},
                     ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
