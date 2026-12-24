#!/usr/bin/env python3
"""pRoute 级联 triage 评测 (2026-12-24).

数据: 已有 247 块双标签 (labels.jsonl), 不重跑布线.
口径: success 缺失按未成功计 (同正式对照). gap = fast 未成功且 high 成功.
策略主口径: 快速档全跑, 只在 fast 失败板里按分数排序升级高努力 (升级 fast
成功板纯浪费). 对照: 全快速 / 全高努力 / 随机升级同数量 (期望值) / 引脚数规则.
算力: 实测 elapsed_s (4 worker 并行墙钟, 含争抢; fast 超时帽 180s, high 900s).
预测分数: 重复 50 次谱系分组分层 5 折 OOF (同正式对照方法), p_fast 复用
output_formal/oof_probs.npz, p_gap 本脚本新训.
CI: 谱系组聚类 bootstrap (整组重抽), 同一套重抽下标供配对比较.
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calibration as cal
import run_formal_analysis as rf
from features_board import MODEL_FEATURES

OUT = os.path.join(HERE, "output_triage")
os.makedirs(OUT, exist_ok=True)
rf.LOGF |= {"n_pins", "connections_all", "connections_signal", "n_nets"}
SEED = 20261224
NBOOT = 1000

# ---------- 数据 ----------
feats = {}
for line in open(os.path.join(HERE, "output_formal", "board_features_formal.jsonl")):
    r = json.loads(line)
    feats[r["board_id"]] = r
lab = {}
for line in open(os.path.join(HERE, "labels.jsonl")):
    r = json.loads(line)
    lab.setdefault(f"{r['source']}__{r['board_id']}", {})[r["profile"]] = r
keys = sorted(lab)
assert len(keys) == 247 and all(k in feats for k in keys)
group = [f"{lab[k]['fast']['source']}+{lab[k]['fast']['genealogy_group'].lower()}" for k in keys]
tier = np.array([lab[k]["fast"]["density_tier"] for k in keys])
source = np.array([lab[k]["fast"]["source"] for k in keys])
yf = np.array([lab[k]["fast"].get("success") is True for k in keys], int)
yh = np.array([lab[k]["high"].get("success") is True for k in keys], int)
tf = np.array([lab[k]["fast"]["elapsed_s"] for k in keys], float)
th = np.array([lab[k]["high"]["elapsed_s"] for k in keys], float)
gap = ((yf == 0) & (yh == 1)).astype(int)
pins = np.array([feats[k]["n_pins"] for k in keys], float)
dens = np.array([feats[k]["density_conn_per_cm2"] for k in keys], float)
fail = yf == 0

oof = np.load(os.path.join(HERE, "output_formal", "oof_probs.npz"))
assert list(oof["keys"]) == keys
p_fast_gbm = oof["oof_gbm_full9"]
p_fast_lr = oof["oof_logreg_full9"]

res = {"protocol": {
    "n_boards": 247, "n_groups": len(set(group)),
    "fast_success": int(yf.sum()), "high_success": int(yh.sum()),
    "gap_fast_fail_high_success": int(gap.sum()),
    "gap_note": "success 缺失按未成功计; 其中 1 块 fast success/completion 缺失 "
                "(pcbench__esp8266_esp-output), 两档 completion 都有值的配对口径 gap=78",
    "neither": int(((yf == 0) & (yh == 0)).sum()),
    "fast_failures": int(fail.sum()),
    "cost": "elapsed_s 实测 (4 worker 并行墙钟; fast 帽 180s, high 帽 900s)",
    "mean_cost_all_fast_s": float(tf.mean()), "mean_cost_all_high_s": float(th.mean()),
    "median_cost_fast_s": float(np.median(tf)), "median_cost_high_s": float(np.median(th)),
    "cv": "repeated 50x grouped+stratified 5-fold OOF, seed 20261224 (gap 目标单独分层)",
    "ci": f"genealogy-group cluster bootstrap x{NBOOT}, shared resamples for paired diffs",
}}

# ---------- 组聚类 bootstrap 下标 (全集) ----------
uniq_groups = sorted(set(group))
g_units = [[i for i, g in enumerate(group) if g == u] for u in uniq_groups]
rng = np.random.default_rng(SEED + 99)
boot_idx = []
for _ in range(NBOOT):
    pick = rng.integers(0, len(g_units), len(g_units))
    boot_idx.append(np.concatenate([g_units[i] for i in pick]))

def auc_ci(p, y, idx_list=boot_idx):
    vals = [cal.auc(p[idx], y[idx]) for idx in idx_list if len(set(y[idx])) == 2]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]

def delta_ci(p, p_ref, y, idx_list=boot_idx):
    vals = [cal.auc(p[idx], y[idx]) - cal.auc(p_ref[idx], y[idx])
            for idx in idx_list if len(set(y[idx])) == 2]
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]

# ---------- 新训 OOF 模型 ----------
STRUCT8 = [c for c in MODEL_FEATURES if c != "n_parts"]  # full9 去规模件数
CORE4 = rf.CORE4
MODEL_DEFS = {
    "pins_only": (["n_pins"], "logreg"),
    "scale3": (["n_pins", "n_parts", "connections_all"], "logreg"),
    "density": (["density_conn_per_cm2"], "logreg"),
    "core4": (CORE4, "logreg"),
    "struct8": (STRUCT8, "logreg"),
    "pins_struct8": (["n_pins"] + STRUCT8, "logreg"),
    "full9_logreg": (MODEL_FEATURES, "logreg"),
    "full9_gbm": (MODEL_FEATURES, "gbm"),
    "pins_gbm": (["n_pins"], "gbm"),
    "pins_struct8_gbm": (["n_pins"] + STRUCT8, "gbm"),
    "pinpitch_only": (["pin_pitch_p10_mm"], "logreg"),
}

def train_oof(y, folds_list, names):
    out = {}
    for name in names:
        cols, kind = MODEL_DEFS[name]
        X = rf.design(feats, keys, cols)
        p, aucs, _ = rf.oof_predict(X, y, folds_list, kind)
        out[name] = p
        print(f"oof {name}: auc={cal.auc(p, y):.4f} rep={np.mean(aucs):.4f}+/-{np.std(aucs):.4f}",
              flush=True)
    return out

# gap 目标
folds_gap = rf.make_folds(gap, group)
gap_models = ["pins_only", "scale3", "density", "core4", "struct8", "pins_struct8",
              "full9_logreg", "full9_gbm", "pinpitch_only"]
p_gap = train_oof(gap, folds_gap, gap_models)

res["gap_prediction"] = {"target": "gap (fast fail & high success) vs rest, n=247",
                         "n_pos": int(gap.sum()), "base_rate": float(gap.mean()), "models": {}}
for name in gap_models:
    res["gap_prediction"]["models"][name] = {
        "auc": cal.auc(p_gap[name], gap),
        "auc_ci95_group_boot": auc_ci(p_gap[name], gap),
        "delta_vs_pins_only": cal.auc(p_gap[name], gap) - cal.auc(p_gap["pins_only"], gap),
        "delta_ci95_group_boot": delta_ci(p_gap[name], p_gap["pins_only"], gap)}
# 原始引脚数排序 (不拟合, 方向: 引脚越多越 gap?)
res["gap_prediction"]["pins_raw_rank_auc"] = cal.auc(pins, gap)
res["gap_prediction"]["pins_raw_rank_auc_ci95"] = auc_ci(pins, gap)
# 条件口径: fast 失败子集内预测 gap (triage 实际排序场景)
res["gap_prediction"]["conditional_on_fast_fail"] = {
    "n": int(fail.sum()), "n_pos": int(gap[fail].sum()),
    "base_rate": float(gap[fail].mean()), "models": {}}
fail_idx = np.where(fail)[0]
boot_fail = []
rng2 = np.random.default_rng(SEED + 100)
fail_groups = [group[i] for i in fail_idx]
fu = sorted(set(fail_groups))
f_units = [[j for j, g in enumerate(fail_groups) if g == u] for u in fu]
for _ in range(NBOOT):
    pick = rng2.integers(0, len(f_units), len(f_units))
    boot_fail.append(np.concatenate([f_units[i] for i in pick]))
for name in gap_models:
    p, y = p_gap[name][fail], gap[fail]
    res["gap_prediction"]["conditional_on_fast_fail"]["models"][name] = {
        "auc": cal.auc(p, y), "auc_ci95_group_boot": auc_ci(p, y, boot_fail),
        "delta_vs_pins_only": cal.auc(p, y) - cal.auc(p_gap["pins_only"][fail], y),
        "delta_ci95_group_boot": delta_ci(p, p_gap["pins_only"][fail], y, boot_fail)}
res["gap_prediction"]["conditional_on_fast_fail"]["pins_raw_rank_auc"] = cal.auc(pins[fail], gap[fail])

# fast 目标: 残差化 / 嵌套增量
folds_fast = rf.make_folds(yf, group)
fast_models = ["pins_only", "scale3", "struct8", "pins_struct8", "full9_logreg",
               "pins_gbm", "pins_struct8_gbm", "full9_gbm"]
p_fast_new = train_oof(yf, folds_fast, fast_models)

# 残差化: struct8 各特征对 log 引脚数线性回归 (折内拟合), 残差进 logreg
def residualized_oof(y, folds_list, with_pins):
    Xp = rf.design(feats, keys, ["n_pins"])[:, 0]
    Xs = rf.design(feats, keys, STRUCT8)
    p_sum = np.zeros(len(y))
    for folds in folds_list:
        p = np.full(len(y), np.nan)
        for f in range(rf.K):
            te, tr = folds == f, folds != f
            A = np.column_stack([np.ones(tr.sum()), Xp[tr]])
            coef, *_ = np.linalg.lstsq(A, Xs[tr], rcond=None)
            Rtr = Xs[tr] - A @ coef
            Rte = Xs[te] - np.column_stack([np.ones(te.sum()), Xp[te]]) @ coef
            if with_pins:
                Rtr = np.column_stack([Xp[tr], Rtr]); Rte = np.column_stack([Xp[te], Rte])
            m = rf.fit_logistic(Rtr, y[tr])
            p[te] = rf.pred_logistic(m, Rte)
        p_sum += p
    return p_sum / len(folds_list)

p_resid_only = residualized_oof(yf, folds_fast, with_pins=False)
p_pins_resid = residualized_oof(yf, folds_fast, with_pins=True)
p_fast_new["struct8_residualized_on_pins"] = p_resid_only
p_fast_new["pins_plus_struct8_residuals"] = p_pins_resid

res["residualization_fast_target"] = {
    "target": "fast success, n=247", "n_pos": int(yf.sum()),
    "struct8": STRUCT8, "models": {}}
for name, p in p_fast_new.items():
    res["residualization_fast_target"]["models"][name] = {
        "auc": cal.auc(p, yf), "auc_ci95_group_boot": auc_ci(p, yf),
        "delta_vs_pins_only": cal.auc(p, yf) - cal.auc(p_fast_new["pins_only"], yf),
        "delta_ci95_group_boot": delta_ci(p, p_fast_new["pins_only"], yf)}
# gap 目标同样报嵌套增量 (pins vs pins+struct8 已在 gap_prediction 内)
print("gap/residual done", flush=True)

# ---------- 级联 triage ----------
# 分数: 越大越先升级. 只在 fast 失败板内排序.
scores = {
    "gap_gbm": p_gap["full9_gbm"],
    "gap_logreg": p_gap["full9_logreg"],
    "gap_pins_model": p_gap["pins_only"],
    "margin_band": -np.abs(p_fast_gbm - 0.5),
    "low_pfast": -p_fast_gbm,
    "pins_rule": pins,
    "density_rule": dens,
    "oracle_gap_cheap": gap * 1e6 - th,   # gap 板优先, 其中便宜的先
}
order_fail = {name: fail_idx[np.argsort(-s[fail_idx], kind="stable")]
              for name, s in scores.items()}

def cascade_curve(order):
    """k=0..len(order): (成功数, 平均成本). 基础 = 全快速."""
    succ = yf.sum() + np.concatenate([[0], np.cumsum(gap[order])])
    cost = tf.mean() + np.concatenate([[0], np.cumsum(th[order])]) / len(keys)
    return succ, cost

curves = {name: cascade_curve(o) for name, o in order_fail.items()}
# 随机升级期望曲线
n_fail, n_gap = int(fail.sum()), int(gap.sum())
ks = np.arange(n_fail + 1)
rand_succ = yf.sum() + ks * n_gap / n_fail
rand_cost = tf.mean() + ks * th[fail].mean() / len(keys)
curves["random_expected"] = (rand_succ, rand_cost)

all_high_succ, all_high_cost = int(yh.sum()), float(th.mean())
res["triage"] = {
    "strategy": "fast all + upgrade top-k fast failures to high (score-ranked)",
    "all_fast": {"success": int(yf.sum()), "success_rate": float(yf.mean()),
                 "mean_cost_s": float(tf.mean())},
    "all_high": {"success": all_high_succ, "success_rate": float(yh.mean()),
                 "mean_cost_s": all_high_cost},
    "cascade_upgrade_all_failures": {
        "k": n_fail, "success": int(yf.sum() + n_gap),
        "mean_cost_s": float(tf.mean() + th[fail].sum() / len(keys))},
    "operating_points": {}, "reach_targets": {}, "fixed_budgets": {}}

op_ks = [10, 20, 30, 40, 50, 60, 80, 100, 129]
for name, (succ, cost) in curves.items():
    res["triage"]["operating_points"][name] = {
        str(k): {"success": float(succ[k]), "success_rate": float(succ[k] / 247),
                 "mean_cost_s": float(cost[k]),
                 "cost_vs_all_high": float(cost[k] / all_high_cost),
                 "gap_captured": float(succ[k] - yf.sum())}
        for k in op_ks}

# 达到目标成功数的最小 k 与成本
for target_label, target in [("success_170", 170), ("success_180", 180),
                             ("success_190", 190), ("all_high_success_197", all_high_succ),
                             ("gap_capture_90pct", yf.sum() + 0.9 * n_gap)]:
    row = {}
    for name, (succ, cost) in curves.items():
        hit = np.where(succ >= target)[0]
        if len(hit):
            k = int(hit[0])
            row[name] = {"k": k, "success": float(succ[k]), "mean_cost_s": float(cost[k]),
                         "cost_vs_all_high": float(cost[k] / all_high_cost),
                         "saving_vs_all_high_pct": float(100 * (1 - cost[k] / all_high_cost))}
        else:
            row[name] = None
    res["triage"]["reach_targets"][target_label] = row

# 固定成本预算 (占全高努力平均成本比例) 下最大成功
for frac in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
    budget = frac * all_high_cost
    row = {}
    for name, (succ, cost) in curves.items():
        ok = np.where(cost <= budget)[0]
        k = int(ok[-1]) if len(ok) else 0
        row[name] = {"k": k, "success": float(succ[k]), "mean_cost_s": float(cost[k])}
    res["triage"]["fixed_budgets"][f"budget_{frac}_of_all_high"] = row

# 组聚类 bootstrap: 固定 k 下成功率/成本 CI + 配对差 (gap_gbm vs pins / random 期望)
def boot_cascade(score, k, idx_list=boot_idx):
    succ_rates, costs = [], []
    for idx in idx_list:
        yf_b, gap_b = yf[idx], gap[idx]
        fail_b = np.where(yf_b == 0)[0]
        top = fail_b[np.argsort(-score[idx][fail_b], kind="stable")][:k]
        succ_rates.append((yf_b.sum() + gap_b[top].sum()) / len(idx))
        costs.append(tf[idx].mean() + th[idx][top].sum() / len(idx))
    q = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]
    return q(succ_rates), q(costs), np.array(succ_rates)

res["triage"]["bootstrap_ci"] = {}
boot_succ = {}
for name in ["gap_gbm", "gap_logreg", "margin_band", "low_pfast", "pins_rule"]:
    res["triage"]["bootstrap_ci"][name] = {}
    boot_succ[name] = {}
    for k in [20, 40, 60, 80]:
        s_ci, c_ci, s_vals = boot_cascade(scores[name], k)
        boot_succ[name][k] = s_vals
        res["triage"]["bootstrap_ci"][name][str(k)] = {
            "success_rate_ci95": s_ci, "mean_cost_s_ci95": c_ci}
# 随机期望的 bootstrap (同一重抽内解析期望)
res["triage"]["bootstrap_ci"]["random_expected"] = {}
boot_succ["random_expected"] = {}
for k in [20, 40, 60, 80]:
    vals = []
    for idx in boot_idx:
        yf_b, gap_b = yf[idx], gap[idx]
        nf = int((yf_b == 0).sum())
        vals.append((yf_b.sum() + k * gap_b.sum() / max(nf, 1)) / len(idx))
    vals = np.array(vals); boot_succ["random_expected"][k] = vals
    res["triage"]["bootstrap_ci"]["random_expected"][str(k)] = {
        "success_rate_ci95": [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]}
res["triage"]["paired_success_rate_diff_ci95"] = {}
for other in ["pins_rule", "random_expected", "margin_band"]:
    res["triage"]["paired_success_rate_diff_ci95"][f"gap_gbm_minus_{other}"] = {
        str(k): [float(np.percentile(boot_succ["gap_gbm"][k] - boot_succ[other][k], 2.5)),
                 float(np.percentile(boot_succ["gap_gbm"][k] - boot_succ[other][k], 97.5))]
        for k in [20, 40, 60, 80]}

# 敏感性: 布线前分流 (top-k 直接高努力, 其余只快速, 不升级)
res["direct_triage_sensitivity"] = {
    "note": "top-k by score go straight to high, rest fast only; no cascade upgrade"}
for name in ["gap_gbm", "pins_rule", "low_pfast", "margin_band"]:
    order_all = np.argsort(-scores[name], kind="stable")
    row = {}
    for k in [20, 40, 60, 80, 100]:
        hi = np.zeros(247, bool); hi[order_all[:k]] = True
        succ = int(yh[hi].sum() + yf[~hi].sum())
        cost = float((th[hi].sum() + tf[~hi].sum()) / 247)
        row[str(k)] = {"success": succ, "success_rate": succ / 247, "mean_cost_s": cost,
                       "cost_vs_all_high": cost / all_high_cost}
    res["direct_triage_sensitivity"][name] = row
print("triage done", flush=True)

# ---------- 条件共形分层覆盖 ----------
s4 = np.load(os.path.join(HERE, "output_formal", "stage4_probs.npz"))
splits = json.load(open(os.path.join(HERE, "splits.json")))
cal_keys, test_keys = splits["calibration"], splits["test"]
kidx = {k: i for i, k in enumerate(keys)}
cal_idx = np.array([kidx[k] for k in cal_keys]); test_idx = np.array([kidx[k] for k in test_keys])
assert list(s4["cal_keys"]) == cal_keys and list(s4["test_keys"]) == test_keys

def covered_of(p, y, q):
    has0, has1 = cal.conformal_sets(p, q)
    return np.where(y == 1, has1, has0), has0.astype(int) + has1.astype(int)

def boot_mean_ci(vals, groups_sub, seed):
    units = [[j for j, g in enumerate(groups_sub) if g == u] for u in sorted(set(groups_sub))]
    r = np.random.default_rng(seed)
    out = []
    for _ in range(NBOOT):
        pick = r.integers(0, len(units), len(units))
        idx = np.concatenate([units[i] for i in pick])
        out.append(vals[idx].mean())
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]

res["conformal_conditional"] = {"alpha": 0.1, "target_coverage": 0.9, "models": {}}
for model in ["gbm_full9", "logreg_full9", "density_logreg"]:
    p_cal, p_test = s4[f"{model}__p_cal"], s4[f"{model}__p_test"]
    q_global = float(s4[f"{model}__q"][0])
    y_cal, y_test = yf[cal_idx], yf[test_idx]
    cov, size = covered_of(p_test, y_test, q_global)
    entry = {"q_global": q_global, "n_cal": len(cal_idx), "n_test": len(test_idx),
             "global": {"coverage": float(cov.mean()), "covered_n": int(cov.sum()),
                        "coverage_ci95_group_boot": boot_mean_ci(
                            cov.astype(float), [group[i] for i in test_idx], SEED + 201),
                        "mean_set_size": float(size.mean()),
                        "frac_singleton": float((size == 1).mean())},
             "by_tier_global_q": {}, "mondrian_by_tier": {}, "mondrian_by_source": {}}
    for t in ["low", "mid", "high"]:
        m = tier[test_idx] == t
        entry["by_tier_global_q"][t] = {
            "n": int(m.sum()), "coverage": float(cov[m].mean()),
            "coverage_ci95_group_boot": boot_mean_ci(
                cov[m].astype(float), [group[i] for i in test_idx[m]], SEED + 202),
            "mean_set_size": float(size[m].mean())}
    # Mondrian: 每档单独 q (校准集 OOF)
    for label, strata_cal, strata_test in [
            ("mondrian_by_tier", tier[cal_idx], tier[test_idx]),
            ("mondrian_by_source", source[cal_idx], source[test_idx])]:
        cov_m = np.zeros(len(test_idx), bool); size_m = np.zeros(len(test_idx), int)
        qs = {}
        for s in sorted(set(strata_cal.tolist())):
            mc, mt = strata_cal == s, strata_test == s
            q_s = cal.conformal_quantile(p_cal[mc], y_cal[mc], alpha=0.1)
            qs[s] = {"q": float(q_s), "n_cal": int(mc.sum()), "n_test": int(mt.sum())}
            c_s, sz_s = covered_of(p_test[mt], y_test[mt], q_s)
            cov_m[mt], size_m[mt] = c_s, sz_s
            qs[s].update({"coverage": float(c_s.mean()), "mean_set_size": float(sz_s.mean()),
                          "coverage_ci95_group_boot": boot_mean_ci(
                              c_s.astype(float), [group[i] for i in test_idx[mt]], SEED + 203)})
        entry[label] = {"strata": qs, "overall_coverage": float(cov_m.mean()),
                        "overall_coverage_ci95_group_boot": boot_mean_ci(
                            cov_m.astype(float), [group[i] for i in test_idx], SEED + 204),
                        "mean_set_size": float(size_m.mean()),
                        "frac_singleton": float((size_m == 1).mean())}
    res["conformal_conditional"]["models"][model] = entry
    print(model, "global cov", round(entry["global"]["coverage"], 3),
          "mondrian tier", round(entry["mondrian_by_tier"]["overall_coverage"], 3),
          {t: round(v["coverage"], 3) for t, v in entry["mondrian_by_tier"]["strata"].items()},
          flush=True)

# ---------- 落盘: JSON + Pareto CSV + 图 ----------
with open(os.path.join(OUT, "triage_results.json"), "w") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
with open(os.path.join(OUT, "pareto_curves.csv"), "w") as f:
    f.write("strategy,k_upgraded,success,success_rate,mean_cost_s,cost_vs_all_high\n")
    for name, (succ, cost) in curves.items():
        for k in range(len(succ)):
            f.write(f"{name},{k},{succ[k]:.2f},{succ[k]/247:.4f},{cost[k]:.2f},"
                    f"{cost[k]/all_high_cost:.4f}\n")
np.savez(os.path.join(OUT, "triage_oof_probs.npz"), keys=np.array(keys),
         y_fast=yf, y_high=yh, gap=gap,
         **{f"p_gap_{n}": p for n, p in p_gap.items()},
         **{f"p_fast_{n}": p for n, p in p_fast_new.items()})

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(8, 5.5))
for name in ["gap_gbm", "margin_band", "pins_rule", "random_expected", "oracle_gap_cheap"]:
    succ, cost = curves[name]
    ax.plot(cost, succ / 247, label=name, lw=1.6)
ax.scatter([tf.mean()], [yf.mean()], marker="s", zorder=5, label="all_fast")
ax.scatter([all_high_cost], [yh.mean()], marker="*", s=160, zorder=5, label="all_high")
ax.set_xlabel("mean cost per board (s, measured elapsed)")
ax.set_ylabel("success rate")
ax.set_title("Cascade triage Pareto: fast all + upgrade fast failures")
ax.grid(alpha=0.3); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "pareto.png"), dpi=150)
print("saved", OUT)
print(json.dumps(res["triage"]["reach_targets"], ensure_ascii=False, indent=1))
