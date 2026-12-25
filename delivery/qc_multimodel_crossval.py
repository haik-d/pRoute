#!/usr/bin/env python3
"""6家x20板多模型交叉验正式版, 预注册见 qc_multimodel_prereg.md.
盲评: 模型只见8特征摘要, 不见pRoute p与真值. 各家1次调用判20板.
用法: python3 qc_multimodel_crossval.py [--dry]  结果 data/qc_multimodel_crossval.json
"""
import json, os, random, re, statistics, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.expanduser("~/workspace/custom-connectors/custom.teamorouter/bin/teamorouter.py")
MODELS = ["claude-sonnet-5-6", "gpt-5.4-mini", "gemini-4-hydrogen-free",
          "deepseek-flash-free", "glm-5.3-flash-free", "doubao-seed-2.1-pro"]
FEATS = ["pindens_smooth_peak", "pindens_peak", "rudy_p99", "rudy_peak",
         "rudy_over_1.0cap_frac", "cut19_ratio_mean", "pin_nn_frac_lt0.5",
         "pin_in_overflow_frac"]

def load():
    oof = json.load(open(os.path.join(HERE, "data/oof_struct.json")))
    feats = json.load(open(os.path.join(HERE, "data/struct_feats.json")))
    groups = json.load(open(os.path.join(HERE, "data/board_groups.json")))
    return oof, feats, groups

def select(oof, groups):
    rng = random.Random(20261225)
    chosen, used_groups = [], set()
    for yv in (1, 0):
        idx = [i for i, y in enumerate(oof["y"]) if y == yv]
        rng.shuffle(idx)
        n = 0
        for i in idx:
            k = oof["keys"][i]
            g = groups.get(k, k)
            if g in used_groups:
                continue
            used_groups.add(g); chosen.append(i); n += 1
            if n == 10:
                break
    rng.shuffle(chosen)
    return chosen

def robust_z_max(feats, keys):
    """每板8特征中稳健z最大者(代理热点特征)."""
    stats = {}
    for f in FEATS:
        vals = [feats[k][f] for k in feats if f in feats[k]]
        med = statistics.median(vals)
        iqr = statistics.quantiles(vals, n=4)[2] - statistics.quantiles(vals, n=4)[0] or 1e-9
        stats[f] = (med, iqr)
    out = {}
    for k in keys:
        out[k] = max(FEATS, key=lambda f: (feats[k].get(f, 0) - stats[f][0]) / stats[f][1])
    return out

def auc(probs, ys):
    pos = [p for p, y in zip(probs, ys) if y == 1]
    neg = [p for p, y in zip(probs, ys) if y == 0]
    if not pos or not neg:
        return None
    s = sum(1.0 if a > b else 0.5 if a == b else 0 for a in pos for b in neg)
    return round(s / (len(pos) * len(neg)), 3)

def verdict_of_p(p):
    return "pass" if p > 0.716 else "revise" if p < 0.284 else "abstain"

def score(rows, boards):
    """rows: {board_id: {verdict, prob, top_feature}}"""
    ys = [b["y"] for b in boards]
    probs, verdicts, top_ok, agree = [], [], 0, 0
    for b in boards:
        r = rows.get(b["id"], {})
        probs.append(r.get("prob_fast_success"))
        verdicts.append(r.get("verdict"))
        if r.get("top_feature") == b["zmax_feature"]:
            top_ok += 1
        if r.get("verdict") == b["proute_verdict"]:
            agree += 1
    valid = [(p, y) for p, y in zip(probs, ys) if isinstance(p, (int, float))]
    acc = (sum(1 for p, y in valid if (p >= 0.5) == (y == 1)) / len(valid)) if valid else None
    non_ab = [(v, y) for v, y in zip(verdicts, ys) if v in ("pass", "revise")]
    sel = (sum(1 for v, y in non_ab if (v == "pass") == (y == 1)) / len(non_ab)) if non_ab else None
    return {
        "n_parsed": len(valid),
        "auc": auc([p for p, _ in valid], [y for _, y in valid]) if valid else None,
        "acc_at_0.5": round(acc, 3) if acc is not None else None,
        "abstain_rate": round(verdicts.count("abstain") / len(boards), 3),
        "coverage_non_abstain": round(len(non_ab) / len(boards), 3),
        "selective_acc": round(sel, 3) if sel is not None else None,
        "agree_proute_verdict": round(agree / len(boards), 3),
        "top_feature_proxy_match": round(top_ok / len(boards), 3),
    }

def ask(model, prompt):
    out = subprocess.run(["python3", HELPER, "chat", model, prompt, "6000"],
                         capture_output=True, text=True, timeout=600)
    lines = out.stdout.strip().splitlines()
    usage, body = {}, []
    for ln in lines[1:]:
        if ln.startswith("USAGE "):
            try: usage = json.loads(ln[6:])
            except Exception: pass
        else:
            body.append(ln)
    return (lines[0] if lines else "?"), "\n".join(body), usage

def main():
    oof, feats, groups = load()
    idx = select(oof, groups)
    keys = [oof["keys"][i] for i in idx]
    zmax = robust_z_max(feats, keys)
    boards = []
    for n, i in enumerate(idx, 1):
        k = oof["keys"][i]
        boards.append({
            "id": f"B{n:02d}", "key": k, "y": oof["y"][i],
            "proute_p": round(oof["oof_gbm_struct"][i], 3),
            "proute_verdict": verdict_of_p(oof["oof_gbm_struct"][i]),
            "zmax_feature": zmax[k],
            "features": {f: round(feats[k].get(f, 0), 4) for f in FEATS},
        })
    prompt = (
        "你是PCB布线质检员。下面20块双层板只有结构特征摘要,值越大拥塞/穿越压力越高"
        "(pin_nn_frac_lt0.5=近邻焊盘占比)。判断每块板快速自动布线(FreeRouting快速档)"
        "能否布通。只输出JSON数组20个元素,不要解释,元素格式:"
        '{"board":"B01","verdict":"pass|revise|abstain",'
        '"prob_fast_success":0.0,"top_feature":"特征名"}。'
        "pass=放行快速档,revise=先改布局,abstain=不确定弃权。\n"
        + json.dumps([{"board": b["id"], **b["features"]} for b in boards]))
    if "--dry" in sys.argv:
        print(json.dumps(boards, ensure_ascii=False, indent=1))
        print("PROMPT_CHARS", len(prompt))
        return
    results = []
    for model in MODELS:
        status, text, usage = ask(model, prompt)
        rows = {}
        m = re.search(r"\[.*\]", text, re.S)
        try:
            arr = json.loads(m.group(0)) if m else []
        except Exception:
            arr = []
        for r in arr if isinstance(arr, list) else []:
            if isinstance(r, dict) and r.get("board"):
                rows[str(r["board"])] = {
                    "verdict": r.get("verdict"),
                    "prob_fast_success": r.get("prob_fast_success"),
                    "top_feature": r.get("top_feature")}
        row = {"model": model, "http_status": status, "usage": usage,
               "free": model.endswith("-free"),
               "metrics": score(rows, boards), "answers": rows,
               "raw_excerpt": text[:500]}
        results.append(row)
        print(model, status, json.dumps(row["metrics"], ensure_ascii=False),
              "tokens", usage.get("total_tokens"))
    # 平凡基线 + pRoute 本身同表
    ys = [b["y"] for b in boards]
    baselines = {
        "always_abstain": {"coverage_non_abstain": 0.0, "selective_acc": None,
                           "agree_proute_verdict": round(
                               sum(b["proute_verdict"] == "abstain" for b in boards) / 20, 3)},
        "always_pass_acc": round(sum(ys) / 20, 3),
        "always_revise_acc": round(1 - sum(ys) / 20, 3),
        "proute": score({b["id"]: {"verdict": b["proute_verdict"],
                                   "prob_fast_success": b["proute_p"],
                                   "top_feature": b["zmax_feature"]} for b in boards}, boards),
    }
    out = {"schema": "proute-qc-multimodel-crossval/1",
           "prereg": "qc_multimodel_prereg.md seed=20261225 y分层10/10 同谱系最多1",
           "note": "盲评不见p与真值; n=20只验协议与一致性不作排名; top_feature为代理非空间热点",
           "boards": boards, "baselines": baselines, "results": results,
           "total_tokens": sum(r["usage"].get("total_tokens", 0) or 0 for r in results)}
    path = os.path.join(HERE, "data/qc_multimodel_crossval.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)
    print("baselines", json.dumps(baselines, ensure_ascii=False))
    print("total_tokens", out["total_tokens"], "wrote", path)

if __name__ == "__main__":
    main()
