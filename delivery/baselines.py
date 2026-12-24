"""更强非学习基线(无拟合参数): 切割容量规则与三特征等权手写规则.

输入 data/oof_struct.npz 的 OOF 标签与 data/struct_feats.json(247 板 44 特征,
由管线 struct_boost 导出)。手写规则 = 引脚密度峰值/切割穿越均值/RUDY 超容量
面积占比三者的秩平均等权, 权重未拟合; 三特征族为预注册特征族, 组合形式为
事后选定, 明标。谱系组聚类 bootstrap CI(种子 20261225, 2000 次)。
"""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

def auc(y, score):
    score = np.asarray(score, float); order = np.argsort(score)
    r = np.empty(len(y), float); sv = score[order]; rr = np.arange(len(y), dtype=float)
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        rr[i:j + 1] = rr[i:j + 1].mean(); i = j + 1
    r[order] = rr
    n1 = int(y.sum()); n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 - 1) / 2) / (n1 * n0))

def rank01(v):
    o = np.argsort(v); r = np.empty(len(v)); r[o] = np.arange(len(v))
    return r / (len(v) - 1)

def main():
    d = np.load(os.path.join(HERE, "data/oof_struct.npz"), allow_pickle=True)
    keys = list(d["keys"]); y = d["y"]
    feats = json.load(open(os.path.join(HERE, "data/struct_feats.json")))
    groups = json.load(open(os.path.join(HERE, "data/board_groups.json")))
    col = lambda n: np.array([feats[k][n] for k in keys], float)
    scores = {
        "cut_capacity_rule": -col("cut19_ratio_mean"),
        "rudy_overflow_rule": -col("rudy_over_1.0cap_frac"),
        "hand_rule_rankavg3": -(rank01(col("pindens_smooth_peak"))
                                + rank01(col("cut19_ratio_mean"))
                                + rank01(col("rudy_overflow_frac_pos"))) / 3,
        "gbm_struct_oof": d["oof_gbm_struct"],
        "density_logreg_oof": d["oof_density_logreg"],
    }
    g = np.array([groups[k] for k in keys])
    uniq = list(dict.fromkeys(g)); by = {u: np.where(g == u)[0] for u in uniq}
    rng = np.random.default_rng(20261225)
    boots = {n: [] for n in scores}; diff = []
    for _ in range(2000):
        idx = np.concatenate([by[u] for u in rng.choice(uniq, len(uniq), replace=True)])
        if y[idx].sum() in (0, len(idx)):
            continue
        for n, v in scores.items():
            boots[n].append(auc(y[idx], v[idx]))
        diff.append(auc(y[idx], scores["gbm_struct_oof"][idx])
                    - auc(y[idx], scores["hand_rule_rankavg3"][idx]))
    out = {}
    for n, v in scores.items():
        out[n] = {"auc": round(auc(y, v), 3),
                  "ci95": [round(float(np.percentile(boots[n], q)), 3) for q in (2.5, 97.5)]}
    out["gbm_minus_hand"] = {"diff": round(out["gbm_struct_oof"]["auc"]
                                           - out["hand_rule_rankavg3"]["auc"], 3),
                             "ci95": [round(float(np.percentile(diff, q)), 3) for q in (2.5, 97.5)]}
    out["n"] = len(keys); out["note"] = "手写规则等权未拟合, 组合事后选定; CI 谱系组聚类 bootstrap"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    json.dump(out, open(os.path.join(HERE, "data/baselines.json"), "w"),
              ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
