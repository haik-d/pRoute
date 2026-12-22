#!/usr/bin/env python3
"""pRoute 候选模型基准 + SHAP + 归档导出 (原理图段, PCBench 1156 块).

方法借鉴 HK 前作 shiny-binary-modeling-platform (DOI 10.3389/fphar.2026.1905644)
的工作流形态: 候选模型统一基准 -> 选定模型全量部署 -> 全局/局部 SHAP 解释
-> 归档导出 (冻结模型 + 特征清单 + 指标 + 复现命令). 只借方法, 不抄代码.

数据/特征/标签与 schematic_baseline.py 完全一致: Freerouting 2.5.0 plain,
每板最新运行 unrouted_connections==0 为布通; 20 个原理图阶段全局特征,
不用坐标/tier/布线后统计.

用法:
  python candidate_benchmark.py /path/to/benchmarks.jsonl [--out experiments/archive]
依赖: scikit-learn; lightgbm / shap 可选 (缺失时自动跳过并在 metrics.json 标注,
SHAP 缺失时退化为 permutation importance).
归档: model.pkl 只留本地 (大文件不推仓), manifest.json 记录其 sha256/大小;
推仓的是清单、指标、重要性表和本脚本.
"""
import argparse, hashlib, json, math, os, pickle, platform, sys, time
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import sklearn

try:
    from lightgbm import LGBMClassifier
    HAS_LGBM = True
except Exception:
    HAS_LGBM = False
try:
    import shap
    HAS_SHAP = True
except Exception:
    HAS_SHAP = False

SEED = 42

# ---------- 数据 (与 schematic_baseline.py 同口径) ----------
def load_boards(path, suffix="2.5.0"):
    rows = [json.loads(l) for l in open(path)]
    boards = {}
    for r in rows:
        if r["cache_key"].split("--")[-2] != suffix:
            continue
        k = r["fixture"]["relative_path"]
        if k not in boards or r["run_at"] > boards[k]["run_at"]:
            boards[k] = r
    return boards

def _bs(r):
    for ph in ("fanout", "autorouter"):
        b = r["phases"].get(ph, {}).get("before", {}).get("board_statistics")
        if b:
            return b
    return None

def features(r):
    b = _bs(r)
    if b is None:
        return None
    f = r["fixture"]
    layers = float(f["layer_count"]); sig = float(b["layers"]["signal_count"])
    nets = float(b["nets"]["total_count"]); comps = float(f["component_count"])
    pins = float(b["pads"]["total_count"]); conn = float(b["connections"]["maximum_count"])
    smd = float(b["fanout"]["total_smd_pins"]); area = float(b["board"]["area_cm2"])
    w = abs(float(b["board"]["size"]["width"])); h = abs(float(b["board"]["size"]["height"]))
    aspect = max(w, h) / max(min(w, h), 1e-9); long_mm = max(w, h) / 10.0; eps = 1e-9
    return {
        "layers": layers, "signal_layers": sig,
        "log_nets": math.log1p(nets), "log_comps": math.log1p(comps),
        "log_pins": math.log1p(pins), "log_conn": math.log1p(conn),
        "log_area_cm2": math.log(max(area, eps)), "log_long_mm": math.log(max(long_mm, eps)),
        "aspect": aspect, "smd_ratio": smd / max(pins, 1),
        "comp_density": comps / max(area, eps), "pin_density": pins / max(area, eps),
        "net_density": nets / max(area, eps), "conn_density": conn / max(area, eps),
        "pins_per_comp": pins / max(comps, 1), "pins_per_net": pins / max(nets, 1),
        "conn_per_net": conn / max(nets, 1),
        "conn_per_area_layer": conn / max(area * sig, eps),
        "pin_per_area_layer": pins / max(area * sig, eps),
        "area_per_pin": area / max(pins, 1),
    }, f.get("tier")

# ---------- 候选模型 (常规默认附近, 不做超参搜索, 与基线可比) ----------
def make_models():
    m = {
        "logreg": make_pipeline(StandardScaler(),
                                LogisticRegression(C=1.0, max_iter=2000)),
        "random_forest": RandomForestClassifier(
            n_estimators=500, min_samples_leaf=2, n_jobs=-1, random_state=SEED),
        "hgb": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
            min_samples_leaf=20, l2_regularization=1.0, random_state=SEED),
        "mlp": make_pipeline(StandardScaler(),
                             MLPClassifier(hidden_layer_sizes=(64, 32), alpha=1.0,
                                           max_iter=1000, early_stopping=True,
                                           random_state=SEED)),
    }
    if HAS_LGBM:
        m["lightgbm"] = LGBMClassifier(
            n_estimators=400, learning_rate=0.05, num_leaves=31,
            min_child_samples=20, reg_lambda=1.0, random_state=SEED, verbose=-1)
    return m

PARAMS = {
    "logreg": "StandardScaler + LogisticRegression(C=1.0)",
    "random_forest": "RandomForest(500 trees, min_samples_leaf=2)",
    "hgb": "HistGradientBoosting(300 iter, lr=0.05, leaves=31, min_leaf=20, L2=1.0)",
    "lightgbm": "LGBM(400 trees, lr=0.05, leaves=31, min_child=20, lambda=1.0)",
    "mlp": "StandardScaler + MLP(64,32; alpha=1.0, early_stopping)",
}

def ece(y_true, p, bins=10):
    edges = np.linspace(0, 1, bins + 1); out = 0.0
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.sum():
            out += m.mean() * abs(p[m].mean() - y_true[m].mean())
    return float(out)

def metrics(y, p):
    return dict(auc=float(roc_auc_score(y, p)),
                acc=float(accuracy_score(y, p >= 0.5)),
                brier=float(brier_score_loss(y, p)),
                logloss=float(log_loss(y, np.clip(p, 1e-9, 1 - 1e-9))),
                ece=ece(y, p))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("benchmarks_jsonl")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "archive"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    boards = load_boards(args.benchmarks_jsonl)
    data = []
    for k, r in sorted(boards.items()):
        fe = features(r)
        if fe is None:
            continue
        x, tier = fe
        data.append(dict(board=k, x=x, tier=tier,
                         y=int(r["quality"]["unrouted_connections"] == 0)))
    names = list(data[0]["x"].keys())
    X = np.array([[d["x"][n] for n in names] for d in data])
    y = np.array([d["y"] for d in data])
    non_a = np.array([d["tier"] != "A" for d in data])
    print(f"n={len(y)} pos_rate={y.mean():.3f} non_tier_a={non_a.sum()} "
          f"lightgbm={HAS_LGBM} shap={HAS_SHAP}")

    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
    results, oof = {}, {}
    for name, proto in make_models().items():
        from sklearn.base import clone
        p = np.zeros(len(y)); fold_aucs = []; t_fit = 0.0
        for tr, te in cv.split(X, y):
            model = clone(proto)
            t0 = time.perf_counter(); model.fit(X[tr], y[tr]); t_fit += time.perf_counter() - t0
            p[te] = model.predict_proba(X[te])[:, 1]
            fold_aucs.append(roc_auc_score(y[te], p[te]))
        oof[name] = p
        r = metrics(y, p)
        r.update(auc_fold_mean=float(np.mean(fold_aucs)), auc_fold_sd=float(np.std(fold_aucs)),
                 auc_non_tier_a=float(roc_auc_score(y[non_a], p[non_a])),
                 acc_non_tier_a=float(accuracy_score(y[non_a], p[non_a] >= 0.5)),
                 train_time_5fold_s=t_fit, params=PARAMS[name])
        results[name] = r
        print(f"{name:14s} AUC={r['auc']:.4f}±{r['auc_fold_sd']:.4f} acc={r['acc']:.4f} "
              f"ECE={r['ece']:.4f} Brier={r['brier']:.4f} nonA_AUC={r['auc_non_tier_a']:.4f} "
              f"train5={t_fit:.2f}s")

    # 选型: 主看非 Tier A AUC (难板子集, 见原理图段基线立的门槛), 全集 AUC 次之
    ranked = sorted(results, key=lambda k: (results[k]["auc_non_tier_a"], results[k]["auc"]),
                    reverse=True)
    best = ranked[0]
    print("ranking (non-TierA AUC):", ranked, "-> selected:", best)

    # 全量部署 (冻结模型) + 解释
    final = make_models()[best]
    t0 = time.perf_counter(); final.fit(X, y); t_full = time.perf_counter() - t0

    # permutation importance: 每折测试折, 与基线同口径 (对选定模型)
    from sklearn.base import clone
    drops = np.zeros(len(names))
    for tr, te in cv.split(X, y):
        m = clone(make_models()[best]).fit(X[tr], y[tr])
        pi = permutation_importance(m, X[te], y[te], n_repeats=5,
                                    random_state=SEED, scoring="roc_auc")
        drops += pi.importances_mean / 5
    perm = {n: float(d) for n, d in sorted(zip(names, drops), key=lambda kv: -kv[1])}

    # SHAP: 对最优树模型 (RF/HGB/LightGBM 中非A AUC 最高者) 用 TreeExplainer;
    # 若 shap 不可用, 只报 permutation 并在 manifest 明说.
    shap_info = {"available": HAS_SHAP}
    tree_candidates = [k for k in ranked if k in ("random_forest", "hgb", "lightgbm")]
    if HAS_SHAP and tree_candidates:
        shap_model_name = tree_candidates[0]
        sm = make_models()[shap_model_name].fit(X, y)
        explainer = shap.TreeExplainer(sm)
        sv = explainer.shap_values(X)
        if isinstance(sv, list):            # 旧版二分类返回 list
            sv = sv[1]
        sv = np.asarray(sv)
        if sv.ndim == 3:                    # (n, features, classes)
            sv = sv[:, :, 1]
        mean_abs = np.abs(sv).mean(axis=0)
        shap_global = {n: float(v) for n, v in
                       sorted(zip(names, mean_abs), key=lambda kv: -kv[1])}
        # 局部解释: 预测概率最高/中位/最低各一块板, top5 特征贡献
        p_full = sm.predict_proba(X)[:, 1]
        picks = {"highest_pred": int(np.argmax(p_full)),
                 "median_pred": int(np.argsort(p_full)[len(y) // 2]),
                 "lowest_pred": int(np.argmin(p_full))}
        local = {}
        for label, i in picks.items():
            order = np.argsort(-np.abs(sv[i]))[:5]
            local[label] = dict(board=data[i]["board"], y=int(y[i]),
                                pred=float(p_full[i]),
                                top=[dict(feature=names[j], value=float(X[i][j]),
                                          shap=float(sv[i][j])) for j in order])
        shap_info.update(model=shap_model_name, global_mean_abs=shap_global, local=local)
        print("SHAP model:", shap_model_name, "top:", list(shap_global.items())[:5])
    print("perm top:", list(perm.items())[:5])

    # ---------- 归档导出 ----------
    model_path = os.path.join(args.out, "model.pkl")
    with open(model_path, "wb") as fh:
        pickle.dump(dict(model=final, model_name=best, features=names), fh)
    blob = open(model_path, "rb").read()
    manifest = dict(
        selected_model=best, selection_rule="max OOF AUC on non-Tier-A subset, tie-break full AUC",
        ranking=ranked, n_boards=len(y), pos_rate=float(y.mean()),
        label="Freerouting 2.5.0 plain, latest run per board, unrouted_connections==0",
        data_source="freerouting benchmarks.jsonl (PCBench)",
        cv="StratifiedKFold(5, shuffle=True, random_state=42), OOF metrics",
        features=names,
        model_file=dict(name="model.pkl", bytes=len(blob),
                        sha256=hashlib.sha256(blob).hexdigest(),
                        note="local only, not pushed to git (see .gitignore)"),
        full_fit_time_s=t_full,
        versions=dict(python=platform.python_version(), sklearn=sklearn.__version__,
                      numpy=np.__version__,
                      lightgbm=(__import__("lightgbm").__version__ if HAS_LGBM else None),
                      shap=(shap.__version__ if HAS_SHAP else None)),
        reproduce="python experiments/candidate_benchmark.py <benchmarks.jsonl> --out experiments/archive",
    )
    json.dump(manifest, open(os.path.join(args.out, "manifest.json"), "w"),
              indent=1, ensure_ascii=False)
    json.dump(dict(features=names, count=len(names),
                   note="原理图阶段全局特征, 定义见 schematic_baseline.py / candidate_benchmark.py features()"),
              open(os.path.join(args.out, "features.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(dict(results=results, selected=best, permutation_importance=perm, shap=shap_info),
              open(os.path.join(args.out, "metrics.json"), "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(args.out, "importance.csv"), "w") as fh:
        fh.write("feature,permutation_auc_drop,shap_mean_abs\n")
        sg = shap_info.get("global_mean_abs", {})
        for n in names:
            fh.write(f"{n},{perm[n]:.6f},{sg.get(n, '')}\n")
    with open(os.path.join(args.out, "oof_predictions.csv"), "w") as fh:
        fh.write("board,tier,y," + ",".join(f"p_{k}" for k in oof) + "\n")
        for i, d in enumerate(data):
            fh.write(f"{d['board']},{d['tier']},{y[i]}," +
                     ",".join(f"{oof[k][i]:.6f}" for k in oof) + "\n")
    with open(os.path.join(args.out, ".gitignore"), "w") as fh:
        fh.write("model.pkl\n*.pkl\n")
    with open(os.path.join(args.out, "README.md"), "w") as fh:
        fh.write("# 候选模型归档\n\n"
                 f"选定模型: `{best}` (选型规则见 manifest.json). `model.pkl` 只留本地不推仓, "
                 "manifest.json 记录其 sha256 与大小.\n\n"
                 "复现:\n\n```bash\n"
                 "python experiments/candidate_benchmark.py <benchmarks.jsonl> --out experiments/archive\n"
                 "```\n\n"
                 "文件: manifest.json (清单/版本/复现命令), features.json (特征清单), "
                 "metrics.json (各候选 5 折 OOF 指标 + permutation/SHAP), "
                 "importance.csv, oof_predictions.csv (逐板折外预测).\n")
    print("archive ->", args.out, "model.pkl", len(blob), "bytes, selected", best)

if __name__ == "__main__":
    main()
