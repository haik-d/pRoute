"""更强非学习基线与三特征组合的选择偏差审计.

基线: 切割容量规则与三特征等权秩平均手写规则(引脚密度峰值/切割穿越均值/
RUDY 超容量面积占比)。秩用并列平均秩: rudy_overflow_frac_pos 有 203/247 个
零值, 任意破并列会让 AUC 随排序实现漂移(旧版未处理并列, 0.804; 修正后
见输出)。权重未拟合, 但组合为事后选定, 故另做选择审计:
  1) 全部 C(44,3)=13244 个三特征等权秩平均组合的 AUC 分布与选中组合百分位;
  2) 折内重选: 谱系分组 5 折 x 10 重复(折分同管线 make_folds, seed
     20261224), 每折只用训练折在全部组合中选 AUC 最高者, 测试折特征经
     训练折经验 CDF 映射后打分, 汇总 OOF AUC。这估计的是"事后挑组合"
     这一程序本身的样本外表现, 不是固定组合的。
输入 data/oof_struct.npz 与 data/struct_feats.json(247 板 44 特征)。
CI 为谱系组聚类 bootstrap(种子 20261225, 2000 次)。
"""
import itertools, json, os
from collections import Counter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
HAND = ["pindens_smooth_peak", "cut19_ratio_mean", "rudy_overflow_frac_pos"]


def auc(y, score):
    score = np.asarray(score, float)
    r = rankdata_cols(score[:, None])[:, 0] - 1
    n1 = int(y.sum()); n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 - 1) / 2) / (n1 * n0))


def rankdata_cols(S):
    """逐列并列平均秩(1 起), 纯 numpy 向量化。"""
    S = np.asarray(S, float)
    order = np.argsort(S, axis=0, kind="stable")
    sorted_S = np.take_along_axis(S, order, axis=0)
    n = S.shape[0]; pos = np.arange(n)[:, None]
    boundary = np.ones_like(sorted_S, dtype=bool)
    boundary[1:] = sorted_S[1:] != sorted_S[:-1]
    start = np.maximum.accumulate(np.where(boundary, pos, 0), axis=0)
    end_mark = np.zeros_like(boundary)
    end_mark[:-1] = boundary[1:]; end_mark[-1] = True
    end = np.minimum.accumulate(np.where(end_mark, pos, n)[::-1], axis=0)[::-1]
    ranks = np.empty_like(sorted_S)
    np.put_along_axis(ranks, order, (start + end) / 2, axis=0)
    return ranks + 1


def rank01(v):
    return (rankdata_cols(np.asarray(v, float)[:, None])[:, 0] - 1) / (len(v) - 1)


def combo_aucs(R, y, combos):
    """R: n x 44 并列平均秩(0-1)。返回全部组合等权秩平均规则的 AUC。"""
    C = np.zeros((R.shape[1], len(combos)))
    for i, c in enumerate(combos):
        C[list(c), i] = 1
    S = -(R @ C) / 3
    rk = rankdata_cols(S) - 1
    n1 = int(y.sum()); n0 = len(y) - n1
    return (rk[y == 1].sum(0) - n1 * (n1 - 1) / 2) / (n1 * n0)


def make_folds(y, groups, repeats=10, k=5, seed=20261224):
    """与管线 run_formal_analysis.make_folds 同口径的谱系分组折分。"""
    rng = np.random.default_rng(seed)
    uniq = sorted(set(groups))
    gidx = {g: [i for i, gg in enumerate(groups) if gg == g] for g in uniq}
    gpos = {g: int(y[gidx[g]].sum()) for g in uniq}
    all_folds = []
    for _ in range(repeats):
        order = uniq[:]
        rng.shuffle(order)
        order.sort(key=lambda g: -gpos[g])
        fold_pos, fold_tot, fold_of = [0] * k, [0] * k, {}
        for g in order:
            if gpos[g] > 0:
                f = min(range(k), key=lambda i: (fold_pos[i], fold_tot[i]))
            else:
                f = min(range(k), key=lambda i: (fold_tot[i], fold_pos[i]))
            fold_of[g] = f
            fold_pos[f] += gpos[g]
            fold_tot[f] += len(gidx[g])
        all_folds.append(np.array([fold_of[g] for g in groups]))
    return all_folds


def cdf_map(train_X, X):
    """把 X 各列映射为训练集经验 CDF 分位(并列取中点), 0-1。"""
    out = np.empty_like(X, float)
    for j in range(X.shape[1]):
        tr = np.sort(train_X[:, j])
        lo = np.searchsorted(tr, X[:, j], side="left")
        hi = np.searchsorted(tr, X[:, j], side="right")
        out[:, j] = (lo + hi) / 2 / len(tr)
    return out


def selection_audit(X, y, groups, names):
    combos = np.array(list(itertools.combinations(range(X.shape[1]), 3)))
    R = (rankdata_cols(X) - 1) / (len(y) - 1)
    aucs = combo_aucs(R, y, combos)
    sel = tuple(sorted(names.index(n) for n in HAND))
    sel_i = int(np.where((combos == sel).all(1))[0][0])
    top_i = int(np.argmax(aucs))
    dist = {
        "n_combos": int(len(combos)),
        "percentiles": {str(q): round(float(np.percentile(aucs, q)), 3)
                        for q in (5, 25, 50, 75, 90, 95, 99)},
        "max_auc": round(float(aucs[top_i]), 3),
        "max_combo": [names[j] for j in combos[top_i]],
        "selected_auc": round(float(aucs[sel_i]), 3),
        "selected_rank_desc": int((aucs > aucs[sel_i]).sum()) + 1,
        "selected_percentile": round(float(100 * (aucs <= aucs[sel_i]).mean()), 2),
        "n_combos_ge_0.80": int((aucs >= 0.80).sum()),
    }
    # 折内重选: 每折训练内选最优组合, 测试折 CDF 映射打分
    repeat_aucs, fixed_aucs, train_aucs, chosen = [], [], [], []
    for folds in make_folds(y, list(groups), repeats=10):
        oof = np.full(len(y), np.nan)
        oof_fixed = np.full(len(y), np.nan)
        for f in range(5):
            te, tr = folds == f, folds != f
            Rtr = (rankdata_cols(X[tr]) - 1) / (tr.sum() - 1)
            tr_aucs = combo_aucs(Rtr, y[tr], combos)
            best = int(np.argmax(tr_aucs))
            train_aucs.append(float(tr_aucs[best]))
            chosen.append(tuple(names[j] for j in combos[best]))
            Pte = cdf_map(X[tr], X[te])
            oof[te] = -Pte[:, list(combos[best])].mean(1)
            oof_fixed[te] = -Pte[:, list(sel)].mean(1)
        repeat_aucs.append(auc(y, oof))
        fixed_aucs.append(auc(y, oof_fixed))
    reselection = {
        "protocol": "谱系5折x10重复, 折内全组合选优, 测试经训练CDF映射",
        "oof_auc_mean": round(float(np.mean(repeat_aucs)), 3),
        "oof_auc_sd": round(float(np.std(repeat_aucs)), 3),
        "oof_auc_per_repeat": [round(float(a), 3) for a in repeat_aucs],
        "in_fold_selected_train_auc_mean": round(float(np.mean(train_aucs)), 3),
        "fixed_hand_combo_oof_auc_mean": round(float(np.mean(fixed_aucs)), 3),
        "chosen_combo_top5": [[list(c), n] for c, n in Counter(chosen).most_common(5)],
        "n_distinct_chosen": len(set(chosen)),
        "hand_combo_chosen_times": int(Counter(chosen)[tuple(names[j] for j in sel)]),
    }
    return dist, reselection


def main():
    d = np.load(os.path.join(HERE, "data/oof_struct.npz"), allow_pickle=True)
    keys = list(d["keys"]); y = d["y"]
    feats = json.load(open(os.path.join(HERE, "data/struct_feats.json")))
    groups_d = json.load(open(os.path.join(HERE, "data/board_groups.json")))
    names = list(feats[keys[0]].keys())
    X = np.array([[feats[k][n] for n in names] for k in keys], float)
    col = lambda n: X[:, names.index(n)]
    scores = {
        "cut_capacity_rule": -col("cut19_ratio_mean"),
        "rudy_overflow_rule": -col("rudy_over_1.0cap_frac"),
        "hand_rule_rankavg3": -np.mean([rank01(col(n)) for n in HAND], axis=0),
        "gbm_struct_oof": d["oof_gbm_struct"],
        "density_logreg_oof": d["oof_density_logreg"],
    }
    g = np.array([groups_d[k] for k in keys])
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
    dist, reselection = selection_audit(X, y, g, names)
    out["combo_distribution"] = dist
    out["fold_reselection"] = reselection
    out["n"] = len(keys)
    out["note"] = ("手写规则等权未拟合, 组合事后选定; 秩为并列平均秩"
                   "(旧版未处理并列得 0.804, 已修正); CI 谱系组聚类 bootstrap")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    json.dump(out, open(os.path.join(HERE, "data/baselines.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
