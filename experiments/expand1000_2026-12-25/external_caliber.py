#!/usr/bin/env python3
"""pRoute 千板对外口径补齐 (2026-12-26). 纯本地, 只读已有实测文件.

基线选择规则 (先于看 test231 基线结果写死, 不许事后改):
- 主基线 = 旧手写规则原定义 (delivery/baselines.py HAND): 三特征
  [pindens_smooth_peak, cut19_ratio_mean, rudy_overflow_frac_pos] 等权,
  方向固定为特征越大越难 (分数取负), 组合与权重不重选、不拟合.
  旧口径在 247 板内用全集秩; 同集 test231 复算改用 train462 经验 CDF
  映射 test 特征 (与 baselines.py 折内重选审计的 fixed combo 同法),
  避免用 test 自身分布定秩. 这是唯一与旧定义不同的地方, 明标.
- 次基线 = 旧单特征切割容量规则 -cut19_ratio_mean (同为旧定义, 非新挑).
- 禁止在 test 上选特征/阈值/方向; 上面两条之外不再报别的基线.
- AUC CI 与模型-手写配对差: 谱系整群 bootstrap 2000 次, seed 20261226.
  模型 p 取 retrain1000_test_pred.jsonl (4 位小数), 与 results 0.839 核对.
"""
import collections, json, os, statistics, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retrain1000 as R  # assemble(): 957 板 y/tier/group/layers/parts/batch

HAND = ["pindens_smooth_peak", "cut19_ratio_mean", "rudy_overflow_frac_pos"]
SEED = 20261226

def jl(name):
    return [json.loads(l) for l in open(os.path.join(HERE, name))]

def auc(y, s):
    y = np.asarray(y); s = np.asarray(s, float)
    order = np.argsort(s, kind="stable"); ranks = np.empty(len(s), float)
    ss = s[order]; i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    n1 = int(y.sum()); n0 = len(y) - n1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))

def cluster_boot(y, scores, groups, n=2000):
    """scores: dict name->array; 返回各 AUC CI 与 model-hand 配对差 CI."""
    rng = np.random.default_rng(SEED)
    uniq = sorted(set(groups))
    gidx = {g: np.where(np.array(groups) == g)[0] for g in uniq}
    vals = {k: [] for k in scores}; diff = []
    for _ in range(n):
        pick = rng.choice(len(uniq), len(uniq), replace=True)
        idx = np.concatenate([gidx[uniq[i]] for i in pick])
        if len(set(y[idx])) < 2:
            continue
        for k, v in scores.items():
            vals[k].append(auc(y[idx], v[idx]))
        if "model" in scores and "hand" in scores:
            diff.append(auc(y[idx], scores["model"][idx]) - auc(y[idx], scores["hand"][idx]))
    ci = {k: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
          for k, v in vals.items()}
    dci = [round(float(np.percentile(diff, 2.5)), 3), round(float(np.percentile(diff, 97.5)), 3)] if diff else None
    return ci, dci

def cdf_map(train_v, v):
    tr = np.sort(np.asarray(train_v, float)); v = np.asarray(v, float)
    lo = np.searchsorted(tr, v, side="left"); hi = np.searchsorted(tr, v, side="right")
    return (lo + hi) / 2 / len(tr)

def main():
    out = {}
    boards = R.assemble()
    res = json.load(open(os.path.join(HERE, "retrain1000_results.json")))
    tri = json.load(open(os.path.join(HERE, "triage1000_results.json")))
    feats = json.load(open(os.path.join(HERE, "struct_feats_957.json")))

    # ---------- 1. 43 块导出失败: 去重(取最终状态) + 原因分类 ----------
    # local: 295 行 / 293 唯一板; 2 板有重试行. 最终失败 = 无任一 ok 行.
    # analog-toolkit 有标签无 export 记录 (287 ok + 1 无记录 = 288 有标签).
    batches = {}
    for name, expf, labf, frf, prefix in [
        ("local294", "export_local294.jsonl", "labels_local294.jsonl", "frozen_local294.json", "corpus__"),
        ("missing359", "export_missing359.jsonl", "labels_missing359.jsonl", "frozen_missing359.json", ""),
    ]:
        rows = jl(expf)
        by = collections.defaultdict(list)
        for r in rows:
            by[r["board"]].append(r)
        labelled = {r["board_id"] for r in jl(labf)}
        frozen = {b["id"]: b for b in json.load(open(os.path.join(HERE, frf)))["boards"]}
        fails, cats = [], collections.Counter()
        for board, rs in by.items():
            if any(r["ok"] for r in rs):
                continue
            last = rs[-1]
            if "TimeoutExpired" in str(last.get("error", "")):
                cat = "timeout_300s"
            elif last.get("rc") == 0 and last.get("bytes") == 0:
                cat = "rc0_empty_output"
            elif last.get("rc") not in (0, None):
                cat = "rc_nonzero"
            else:
                cat = "other"
            cats[cat] += 1
            meta = frozen.get(board[len(prefix):] if prefix and board.startswith(prefix) else board, {})
            fails.append(dict(board=board, category=cat, attempts=len(rs),
                              layers=meta.get("layers"), parts=meta.get("parts"),
                              tier=meta.get("tier")))
        batches[name] = dict(
            export_rows=len(rows), export_unique_boards=len(by),
            retry_boards=sorted(k for k, v in by.items() if len(v) > 1),
            retry_recovered=sorted(k for k, v in by.items()
                                   if len(v) > 1 and any(r["ok"] for r in v)),
            labelled=len(labelled),
            labelled_without_export_record=sorted(labelled - set(by)),
            final_failures=len(fails), failure_categories=dict(cats), failures=fails)
    all_fails = batches["local294"]["failures"] + batches["missing359"]["failures"]
    assert len(all_fails) == 43, len(all_fails)
    assert not any(f["board"] in {r["board_id"] for r in jl("labels_local294.jsonl")}
                   | {r["board_id"] for r in jl("labels_missing359.jsonl")} for f in all_fails)
    out["export_failures"] = dict(
        total=43, by_batch={k: {kk: vv for kk, vv in v.items() if kk != "failures"}
                            for k, v in batches.items()},
        categories=dict(collections.Counter(f["category"] for f in all_fails)),
        layers=dict(collections.Counter(str(f["layers"]) for f in all_fails)),
        tier=dict(collections.Counter(f["tier"] for f in all_fails)),
        parts=dict(min=min(f["parts"] for f in all_fails),
                   median=statistics.median(f["parts"] for f in all_fails),
                   max=max(f["parts"] for f in all_fails)),
        note="失败不替换为预注册口径(千板扩充方案 2026-12-25: 冻结板单后不按结果删板; 导出失败记名单不替换)")

    # 成功率敏感性: 957 已标签 + 43 失败全算失败/全算成功 (分母 1000)
    fast_succ = sum(1 for b in boards.values() if b["y"] == 1)
    lab = {}
    for uid, r in [(f"{r['source']}__{r['board_id']}", r) for r in
                   R.jl(os.path.join(HERE, "..", "pipeline_2026-12-24", "labels.jsonl"))] + \
                  [(f"pcbench__{r['board_id']}", r) for r in
                   R.jl(os.path.join(HERE, "..", "pcbench_preexp_2026-12-25", "labels100.jsonl"))] + \
                  [(r["board_id"], r) for f in ("labels_local294.jsonl", "labels_missing359.jsonl")
                   for r in jl(f)]:
        lab.setdefault(uid, {})[r["profile"]] = r
    high_succ = sum(1 for u in boards if lab[u]["high"].get("success") is True)
    out["success_rate_sensitivity"] = dict(
        labelled_n=len(boards), fast_success=fast_succ, high_success=high_succ,
        fast_rate_957=round(fast_succ / 957, 4), high_rate_957=round(high_succ / 957, 4),
        fast_bounds_if_43_all_fail_or_all_succeed=[round(fast_succ / 1000, 4),
                                                   round((fast_succ + 43) / 1000, 4)],
        high_bounds_if_43_all_fail_or_all_succeed=[round(high_succ / 1000, 4),
                                                   round((high_succ + 43) / 1000, 4)],
        note="957 口径成功率把删失(success=null)计入分母、不计成功; 上下界分母为冻结 1000")

    # ---------- 2. test231 同集基线 ----------
    splits = {k: v["uids"] for k, v in res["splits"].items()}
    pred = {r["uid"]: r for r in jl("retrain1000_test_pred.jsonl")}
    test = splits["test"]; train = splits["train"]
    assert set(test) == set(pred) and len(test) == 231
    y = np.array([pred[u]["y"] for u in test])
    assert all(pred[u]["y"] == boards[u]["y"] for u in test)
    hand = -np.mean([cdf_map([feats[u][c] for u in train], [feats[u][c] for u in test])
                     for c in HAND], axis=0)
    cut = -np.array([feats[u]["cut19_ratio_mean"] for u in test], float)
    model = np.array([pred[u]["p"] for u in test], float)
    groups = [boards[u]["group"] for u in test]
    scores = {"model": model, "hand": hand, "cut19_single": cut}
    ci, dci = cluster_boot(y, scores, groups)
    base = {}
    for name, s in scores.items():
        entry = dict(n=231, auc=round(auc(y, s), 3), ci95_cluster=ci[name])
        for tier in ("A", "B"):
            idx = [i for i, u in enumerate(test) if boards[u]["tier"] == tier]
            entry[f"tier{tier}"] = dict(n=len(idx), auc=round(auc(y[idx], s[idx]), 3))
        base[name] = entry
    base["model_minus_hand"] = dict(diff=round(base["model"]["auc"] - base["hand"]["auc"], 3),
                                    ci95_cluster_paired=dci)
    base["hand_definition"] = ("三特征等权秩平均 [pindens_smooth_peak, cut19_ratio_mean, "
                               "rudy_overflow_frac_pos], 方向固定取负, 组合事后选定于旧247"
                               "(选择偏差已审计: 折内重选 OOF 0.767); test 复算用 train462 CDF 映射")
    base["tier_definition"] = ("A档=2层且10-100器件 (旧347全部在此口径内, 实测 parts 10-98 全2层; "
                               "新批按 inventory.py tier() 同规则); B档=放宽档其余 "
                               "(2/4/6层、5-200器件中不满足A者; 957中B档279全为新批, 含4层107)")
    out["test231_baselines"] = base

    # ---------- 3. 分母对照 / 删失 ----------
    cens = [u for u, b in boards.items() if b["censored"]]
    # 921 内任一档 success=None: 68 (旧347 fast None 13 按二值口径计失败留在主分析,
    # high None 67, 两档皆 None 12; triage 敏感性把这 68 全剔 -> 853)
    any_none_921 = [u for u, b in boards.items() if not b["censored"] and
                    (lab[u]["fast"].get("success") is None
                     or lab[u]["high"].get("success") is None)]
    out["denominators"] = dict(
        frozen_1000="旧347(247+100) + 本地294 + PCBench补359",
        labelled_957="1000 - 43 导出失败 (本地6 + 359批37)",
        usable_921="957 - 36 fast 右删失 (新批 fast 180s 超时 success=null; 旧347有13块fast success=None按旧二值口径计失败、留在921)",
        splits="train462 / cal228 / test231, 谱系(owner+source)整群不跨区, seed 20261226, 贪心均衡 n/正例/B档占比",
        censored_36=dict(by_batch=dict(collections.Counter(boards[u]["batch"] for u in cens)),
                         tier=dict(collections.Counter(boards[u]["tier"] for u in cens)),
                         p_median_main_model=res["results"]["censored_p_median"],
                         definition="fast 180s 超时且无 completion 判定 -> success=null, censored=true; 主分析剔除, 不按失败计"),
        any_none_among_921=len(any_none_921),
        old347_fast_none_counted_as_failure=13,
        triage_denominators="主口径含删失成本: test231 / OOF921 (删失计未成功、成本照付); "
                            "敏感性剔任一档 success=None: test212 (剔19) / OOF853 (剔68)")

    # ---------- 4. 覆盖整套 (从 results 核对重算 repeat 分布) ----------
    r = res["results"]; reps = r["repeat20"]["reps"]
    out["coverage_bundle"] = dict(
        nominal=0.90, q=r["q"],
        main_split=dict(coverage=r["coverage"], wilson_ci95=r["coverage_ci95_wilson"],
                        abstain=r["abstain_rate"], set_size_mean=r["set_size_mean"],
                        empty=r["empty_rate"], singleton_acc=r["singleton_acc"],
                        singleton_n=r["singleton_n"]),
        repeat20=dict(coverage_median=r["repeat20"]["coverage_median"],
                      coverage_p10_p90=r["repeat20"]["coverage_p10_p90"],
                      abstain_median=r["repeat20"]["abstain_median"],
                      abstain_p10_p90=[round(float(np.percentile([x["abstain"] for x in reps], 10)), 3),
                                       round(float(np.percentile([x["abstain"] for x in reps], 90)), 3)],
                      auc_median=r["repeat20"]["auc_median"],
                      auc_p10_p90=r["repeat20"]["auc_p10_p90"]),
        mondrian_tier=r["mondrian_tier"],
        tierA_main_coverage_abstain=[r["test_A"]["coverage"], r["test_A"]["abstain"]],
        note="Mondrian A档覆盖0.848仍低于名义0.90、B档0.967过覆盖, 分层校准未修平; 不许只报0.903")

    # ---------- 5. triage 整套 ----------
    def slim(d):
        s = d["strategies"]
        return dict(n=d["n"], excluded=d["n_excluded_censored"],
                    margin_saving_pct=round(s["margin_band"]["saving_pct"], 1),
                    margin_ci95=[round(x, 1) for x in s["margin_band"]["saving_ci95_group_boot"]],
                    k=s["margin_band"]["k"],
                    random_saving_pct=round(s["random_expected"]["saving_pct"], 1),
                    low_p_saving_pct=round(s["low_p"]["saving_pct"], 1),
                    low_p_ci95=[round(x, 1) for x in s["low_p"]["saving_ci95_group_boot"]])
    out["triage_bundle"] = dict(
        target="fast全跑 + fast失败按 margin(-|p-0.5|) 升级 high, 达 all-high 成功数 86%",
        test231_main_incl_censored_cost=slim(tri["test231_triage_incl_censored_cost"]),
        oof921_main_incl_censored_cost=slim(tri["oof921_triage_incl_censored_cost"]),
        oof921_auc=round(tri["oof921_auc"], 3),
        sensitivity_excl_censored=dict(test212=slim(tri["test231_triage"]),
                                       oof853=slim(tri["oof921_triage"])),
        note=("删失剔除后节省约0: 剔掉 high 900s 超时贵板, all-high 成本被低估, 该口径不作主报; "
              "成本为 elapsed_s 实测墙钟, 跨批次主机不同(VM 4 worker / Windows 8 worker)含并行争抢"))

    json.dump(out, open(os.path.join(HERE, "external_caliber.json"), "w"),
              ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
