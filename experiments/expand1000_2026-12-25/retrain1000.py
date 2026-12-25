#!/usr/bin/env python3
"""千板重训 + 严格 split conformal 三拆分 (2026-12-26).

口径(跑前定死):
- 总体: 冻结1000中有双档标签957板 (旧247+预实验100+本地288+359批322).
- 主终点 y = fast success. 新批右删失 success=None (36板) 主分析剔除,
  敏感性分析按失败计. 旧347超时二值口径不变, 明标.
- 特征: 44结构特征 (delivery/struct_features.struct_one, 与旧管线同源),
  log1p 变换同 struct_boost (含 rudy/pinrudy/peak/cross 的列).
- 模型: GBMStumps 同旧超参 (80, lr0.1, min_leaf3, l2 1), 不调参.
- 严格三拆分: 谱系(owner+source)分组, train/cal/test = 50/25/25,
  seed 20261226, 贪心均衡 n/正例/B档占比. 组不跨分区.
  模型只在 train 拟合; conformal 分位只在 cal 算 (split conformal,
  q = ceil((n_cal+1)*0.9) 阶非一致分数 1-p_true); test 只评估一次.
- 报告: test AUC (谱系整群 bootstrap CI) 全体/A档/B档/2层/4层,
  覆盖率/预测集大小/弃权({0,1})率, Mondrian 按密度? 无密度特征,
  按 tier A/B 分组 conformal 并报. 选择性风险阈值0.8.
  另报 train+cal 重训后在 test 的 AUC 仅作参考? 不做, 避免二次看 test.
"""
import json, os, sys, collections, re
import numpy as np
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
PROUTE = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(PROUTE, "delivery"))
sys.path.insert(0, os.path.join(PROUTE, "experiments", "pipeline_2026-12-24"))
from struct_features import struct_one
from run_formal_analysis import GBMStumps
import calibration as cal

SEED = 20261226

def jl(p): return [json.loads(l) for l in open(p)]

def assemble():
    boards = {}  # uid -> dict(y, censored, tier, group, layers, parts, dsn, batch)
    # 旧247
    groups = json.load(open(os.path.join(PROUTE, "delivery/data/board_groups.json")))
    for r in jl(os.path.join(PROUTE, "experiments/pipeline_2026-12-24/labels.jsonl")):
        if r["profile"] != "fast": continue
        uid = f"{r['source']}__{r['board_id']}"
        boards[uid] = dict(y=1 if r.get("success") is True else 0, censored=False,
            tier="A", group=groups.get(uid, r["genealogy_group"].lower()+"|"+r["source"]),
            layers=2, parts=r["parts"], batch="old247",
            dsn=os.path.join(PROUTE, "experiments/pipeline_2026-12-24/dsn", uid+".dsn"))
    # 预实验100
    for r in jl(os.path.join(PROUTE, "experiments/pcbench_preexp_2026-12-25/labels100.jsonl")):
        if r["profile"] != "fast": continue
        uid = f"pcbench__{r['board_id']}"
        assert uid not in boards, uid
        boards[uid] = dict(y=1 if r.get("success") is True else 0, censored=False,
            tier="A", group=r["genealogy_group"].lower()+"|pcbench",
            layers=2, parts=r["parts"], batch="preexp100",
            dsn=os.path.join(PROUTE, "experiments/pcbench_preexp_2026-12-25/dsn", uid+".dsn"))
    # 本地294
    frozen = {b["id"]: b for b in json.load(open(os.path.join(HERE, "frozen_local294.json")))["boards"]}
    for r in jl(os.path.join(HERE, "labels_local294.jsonl")):
        if r["profile"] != "fast": continue
        uid = r["board_id"]
        assert uid not in boards, uid
        bid = uid.split("__", 1)[1] if uid.startswith(("corpus__", "pcbench__")) else uid
        meta = frozen.get(bid, {})
        repo = meta.get("repo", "")
        owner = repo.split("/")[0].lower() if "/" in repo else bid.split("__")[0].lower()
        boards[uid] = dict(y=None if r["success"] is None else (1 if r["success"] else 0),
            censored=r["success"] is None,
            tier="A" if meta.get("tier") == "A_same_caliber" else "B",
            group=owner+"|"+meta.get("source", "corpus"),
            layers=meta.get("layers"), parts=meta.get("parts"), batch="local294",
            dsn=os.path.join(HERE, "dsn_new/dsn_local294", uid+".dsn"))
    # missing359
    frozen = {b["id"]: b for b in json.load(open(os.path.join(HERE, "frozen_missing359.json")))["boards"]}
    for r in jl(os.path.join(HERE, "labels_missing359.jsonl")):
        if r["profile"] != "fast": continue
        uid = r["board_id"]
        assert uid not in boards, uid
        meta = frozen.get(uid, {})
        m = re.search(r"github\.com/([^/]+)/", meta.get("source", ""))
        owner = m.group(1).lower() if m else uid.lower()
        boards[uid] = dict(y=None if r["success"] is None else (1 if r["success"] else 0),
            censored=r["success"] is None,
            tier="A" if meta.get("tier") == "A_same_caliber" else "B",
            group=owner+"|pcbench",
            layers=meta.get("layers"), parts=meta.get("parts"), batch="missing359",
            dsn=os.path.join(HERE, "dsn_new/dsn_missing359", uid+".dsn"))
    return boards

def extract(boards):
    cache = os.path.join(HERE, "struct_feats_957.json")
    if os.path.exists(cache):
        return json.load(open(cache))
    items = [(b["dsn"], uid) for uid, b in sorted(boards.items())]
    missing = [p for p, _ in items if not os.path.exists(p)]
    print("dsn missing", len(missing), missing[:5], flush=True)
    with Pool(4) as pool:
        res = pool.map(struct_one, items)
    feats, bad = {}, []
    for uid, f, _, err in res:
        if f is None: bad.append((uid, err))
        else: feats[uid] = f
    print("struct ok", len(feats), "bad", bad[:10], flush=True)
    json.dump(feats, open(cache, "w"))
    json.dump(bad, open(os.path.join(HERE, "struct_bad.json"), "w"))
    return feats

def split3(uids, boards, seed=SEED):
    rng = np.random.default_rng(seed)
    groups = collections.defaultdict(list)
    for u in uids: groups[boards[u]["group"]].append(u)
    glist = list(groups.values())
    rng.shuffle(glist)
    glist.sort(key=len, reverse=True)
    targets = {"train": .5, "cal": .25, "test": .25}
    total = len(uids); pos = sum(boards[u]["y"] for u in uids)
    nb = sum(boards[u]["tier"] == "B" for u in uids)
    cur = {k: [0, 0, 0] for k in targets}  # n, pos, B
    assign = {}
    for g in glist:
        gn, gp = len(g), sum(boards[u]["y"] for u in g)
        gb = sum(boards[u]["tier"] == "B" for u in g)
        best = None
        for k, t in targets.items():
            c = cur[k]
            score = (t*total-c[0])/(t*total) + (t*pos-c[1])/(t*pos) + (t*nb-c[2])/max(t*nb,1)
            if best is None or score > best[0]: best = (score, k)
        k = best[1]; assign[k] = assign.get(k, []) + g
        cur[k][0] += gn; cur[k][1] += gp; cur[k][2] += gb
    return assign

def auc_ci(p, y, groups, n=2000, seed=SEED):
    rng = np.random.default_rng(seed)
    uniq = sorted(set(groups)); gidx = {g: np.where(np.array(groups) == g)[0] for g in uniq}
    vals = []
    for _ in range(n):
        pick = rng.choice(len(uniq), len(uniq), replace=True)
        idx = np.concatenate([gidx[uniq[i]] for i in pick])
        if len(set(y[idx])) < 2: continue
        vals.append(cal.auc(p[idx], y[idx]))
    return [round(float(np.percentile(vals, 2.5)), 3), round(float(np.percentile(vals, 97.5)), 3)]

def conformal_q(p, y, alpha=0.1):
    s = np.where(y == 1, 1 - p, p)
    k = int(np.ceil((len(s) + 1) * (1 - alpha)))
    return float(np.sort(s)[min(k, len(s)) - 1])

def pred_sets(p, q):
    sets = []
    for v in p:
        s = set()
        if 1 - v <= q: s.add(1)
        if v <= q: s.add(0)
        sets.append(s)
    return sets

def main():
    boards = assemble()
    print("boards", len(boards), collections.Counter(b["batch"] for b in boards.values()),
          collections.Counter(b["tier"] for b in boards.values()),
          "censored", sum(b["censored"] for b in boards.values()), flush=True)
    feats = extract(boards)
    cols = sorted(set().union(*[set(f) for f in feats.values()]))
    print("cols", len(cols), flush=True)
    # 与旧44列核对
    old = json.load(open(os.path.join(PROUTE, "delivery/data/struct_feats.json")))
    oldcols = sorted(set().union(*[set(f) for f in old.values()]))
    print("old cols", len(oldcols), "diff", set(cols) ^ set(oldcols), flush=True)
    cols = [c for c in oldcols if c in cols]
    logf = {c for c in cols if any(s in c for s in ("rudy", "pinrudy", "peak", "cross"))}
    def X(uids):
        return np.array([[np.log1p(max(feats[u].get(c, 0.0), 0.0)) if c in logf
                          else feats[u].get(c, 0.0) for c in cols] for u in uids], float)
    usable = [u for u in sorted(boards) if u in feats and not boards[u]["censored"]]
    print("usable", len(usable), flush=True)
    parts = split3(usable, boards)
    out = {"seed": SEED, "n_boards_labeled": len(boards),
           "n_censored_excluded": sum(b["censored"] for b in boards.values()),
           "n_feat_ok": len(feats), "cols": cols, "splits": {}}
    P = {}
    for k, uids in parts.items():
        y = np.array([boards[u]["y"] for u in uids])
        out["splits"][k] = dict(n=len(uids), pos=int(y.sum()), pos_rate=round(float(y.mean()),3),
            groups=len(set(boards[u]["group"] for u in uids)),
            tier=dict(collections.Counter(boards[u]["tier"] for u in uids)),
            batch=dict(collections.Counter(boards[u]["batch"] for u in uids)),
            uids=uids)
        print(k, out["splits"][k]["n"], out["splits"][k]["pos_rate"],
              out["splits"][k]["tier"], out["splits"][k]["batch"], flush=True)
    # 组不跨分区核验
    gs = {k: set(boards[u]["group"] for u in v) for k, v in parts.items()}
    assert not (gs["train"] & gs["cal"] or gs["train"] & gs["test"] or gs["cal"] & gs["test"])
    model = GBMStumps().fit(X(parts["train"]), np.array([boards[u]["y"] for u in parts["train"]], float))
    for k in parts: P[k] = model.predict(X(parts[k]))
    ycal = np.array([boards[u]["y"] for u in parts["cal"]])
    yte = np.array([boards[u]["y"] for u in parts["test"]])
    q = conformal_q(P["cal"], ycal)
    sets = pred_sets(P["test"], q)
    cov = np.mean([yte[i] in sets[i] for i in range(len(yte))])
    gte = [boards[u]["group"] for u in parts["test"]]
    res = {"q": round(q, 4),
           "test_auc": round(float(cal.auc(P["test"], yte)), 3),
           "test_auc_ci95_cluster": auc_ci(P["test"], yte, gte),
           "cal_auc": round(float(cal.auc(P["cal"], ycal)), 3),
           "coverage": round(float(cov), 3),
           "coverage_ci95_wilson": None,
           "set_size_mean": round(float(np.mean([len(s) for s in sets])), 3),
           "abstain_rate": round(float(np.mean([len(s) == 2 for s in sets])), 3),
           "empty_rate": round(float(np.mean([len(s) == 0 for s in sets])), 3),
           "singleton_acc": None, "selective_risk_t08": None}
    # Wilson CI
    n = len(yte); z = 1.96; ph = cov
    den = 1 + z*z/n; ctr = (ph + z*z/(2*n))/den
    half = z*np.sqrt(ph*(1-ph)/n + z*z/(4*n*n))/den
    res["coverage_ci95_wilson"] = [round(float(ctr-half),3), round(float(ctr+half),3)]
    sing = [i for i, s in enumerate(sets) if len(s) == 1]
    if sing:
        res["singleton_acc"] = round(float(np.mean([yte[i] in sets[i] for i in sing])), 3)
        res["singleton_n"] = len(sing)
    rec = P["test"] >= 0.8
    if rec.sum():
        res["selective_risk_t08"] = round(float(1 - yte[rec].mean()), 3)
        res["recommend_n_t08"] = int(rec.sum())
    # 分层 AUC + 覆盖
    for name, pred in [("A", lambda b: b["tier"] == "A"), ("B", lambda b: b["tier"] == "B"),
                       ("2layer", lambda b: b["layers"] == 2), ("4layer", lambda b: b["layers"] == 4),
                       ("old347", lambda b: b["batch"] in ("old247", "preexp100")),
                       ("new610", lambda b: b["batch"] in ("local294", "missing359"))]:
        idx = [i for i, u in enumerate(parts["test"]) if pred(boards[u])]
        if len(idx) > 10 and len(set(yte[idx])) == 2:
            res[f"test_{name}"] = dict(n=len(idx), pos_rate=round(float(yte[idx].mean()),3),
                auc=round(float(cal.auc(P["test"][idx], yte[idx])),3),
                coverage=round(float(np.mean([yte[i] in sets[i] for i in idx])),3),
                abstain=round(float(np.mean([len(sets[i]) == 2 for i in idx])),3))
    # Mondrian 按 tier
    mond = {}
    for t in ("A", "B"):
        ci = [i for i, u in enumerate(parts["cal"]) if boards[u]["tier"] == t]
        ti = [i for i, u in enumerate(parts["test"]) if boards[u]["tier"] == t]
        qt = conformal_q(P["cal"][ci], ycal[ci])
        st = pred_sets(P["test"][ti], qt)
        mond[t] = dict(n_cal=len(ci), q=round(qt,4), n_test=len(ti),
            coverage=round(float(np.mean([yte[ti[j]] in st[j] for j in range(len(ti))])),3),
            abstain=round(float(np.mean([len(s) == 2 for s in st])),3))
    res["mondrian_tier"] = mond
    # 敏感性: 删失按失败计, 同模型同 q 在 test+删失(删失不在test, 单独报其 p 分布)
    cens = [u for u in sorted(boards) if boards[u]["censored"] and u in feats]
    if cens:
        pc = model.predict(X(cens))
        res["censored_n"] = len(cens)
        res["censored_p_median"] = round(float(np.median(pc)), 3)
    # 重复20次三拆分敏感性 (同口径, 只报分布防单次拆分偶然)
    reps=[]
    for sd in range(SEED, SEED+20):
        pp = split3(usable, boards, seed=sd)
        m = GBMStumps().fit(X(pp["train"]), np.array([boards[u]["y"] for u in pp["train"]], float))
        pc = m.predict(X(pp["cal"])); pt = m.predict(X(pp["test"]))
        yc = np.array([boards[u]["y"] for u in pp["cal"]]); yt = np.array([boards[u]["y"] for u in pp["test"]])
        qq = conformal_q(pc, yc); ss = pred_sets(pt, qq)
        reps.append(dict(seed=sd, auc=round(float(cal.auc(pt, yt)),3),
            coverage=round(float(np.mean([yt[i] in ss[i] for i in range(len(yt))])),3),
            abstain=round(float(np.mean([len(x)==2 for x in ss])),3), q=round(qq,4)))
    res["repeat20"] = dict(
        auc_median=round(float(np.median([r["auc"] for r in reps])),3),
        auc_p10_p90=[round(float(np.percentile([r["auc"] for r in reps],10)),3),
                     round(float(np.percentile([r["auc"] for r in reps],90)),3)],
        coverage_median=round(float(np.median([r["coverage"] for r in reps])),3),
        coverage_p10_p90=[round(float(np.percentile([r["coverage"] for r in reps],10)),3),
                          round(float(np.percentile([r["coverage"] for r in reps],90)),3)],
        abstain_median=round(float(np.median([r["abstain"] for r in reps])),3),
        reps=reps)
    out["results"] = res
    json.dump(out, open(os.path.join(HERE, "retrain1000_results.json"), "w"),
              ensure_ascii=False, indent=1)
    # 存 test 预测
    with open(os.path.join(HERE, "retrain1000_test_pred.jsonl"), "w") as f:
        for i, u in enumerate(parts["test"]):
            f.write(json.dumps(dict(uid=u, y=int(yte[i]), p=round(float(P["test"][i]),4),
                tier=boards[u]["tier"], batch=boards[u]["batch"],
                pred_set=sorted(sets[i]))) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1), flush=True)

if __name__ == "__main__":
    main()
