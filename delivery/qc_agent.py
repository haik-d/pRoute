#!/usr/bin/env python3
"""pRoute 质检层 Agent 接口: AI 画板 -> pRoute 标注 -> AI 改 -> pRoute 复检。

定位(2026-12-25 HK): 不是画板工具, 是画板 AI 的质检员。
「ai画出来我们标注最可能有问题的地方，ai再检查」。

协议(确定性判定, LLM 只解释不判定):
  annotate <board.dsn|工程.eprj3目录> [--mode model|rule|both]
  recheck  <旧标注.json> <新板> [--mode model|rule|both]
mode: model=GBM+共形(默认, p 已校准); rule=三特征手写规则分数(未校准,
非概率, 无共形集, 轻量兜底); both=模型判定 + 规则分数对照与一致性标记。
输出契约见 contract 字段: p 定义/verdict 枚举/findings 必备字段/
已校准与未校准字段/abstain 语义, 调用方按契约解析, 不要猜字段含义。
画板 AI 读 findings[].action 修改布局, 改完调 recheck; --ci 退出码: pass/accept=0, revise/reject=1, abstain/hold=2。verdict=pass 放行,
revise 继续改, abstain(OOD/不确定) 交人工或直接高努力布线, 不硬判。

findings 来源全部确定性: 共形预测集、OOD、规则失明/规则 pitch、
拥塞热点格(引脚密度 top 格 + 邻近器件 + 穿越网络)。
器件级热点未校准, 只标位置不给概率, 明说。
"""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
Q = 0.6879
SCHEMA = "proute-qc/1"
MODES = ("model", "rule", "both")
HAND_FEATURES = ["pindens_smooth_peak", "cut19_ratio_mean", "rudy_overflow_frac_pos"]

def contract(mode, producer):
    return {
        "schema": SCHEMA, "contract_version": 1, "producer": producer, "mode": mode,
        "p_definition": "p_fast_success = P(FreeRouting 快速档 max_passes=3/180s 完整布通"
                        " | 布局/网表/规则/路由器/努力/种子); 非嘉立创布通保证",
        "verdict_enum": ["pass", "revise", "abstain"],
        "finding_required_fields": ["id", "severity", "kind", "detail", "action"],
        "severity_enum": ["high", "medium", "low"],
        "calibrated_fields": ["p_fast_success", "conformal_set"] if mode != "rule" else [],
        "uncalibrated_fields": ["findings[kind=congestion_hotspot_uncalibrated]", "rule_score"],
        "abstain_semantics": "verdict=abstain 时 p/rule_score 仅供参考, 调用方不得据此放行或否决",
        "null_semantics": "mode=rule 时 p_fast_success/conformal_set 为 null(规则分数不是概率)",
        "model": {"kind": "gbm_struct44", "train_n": 462, "cal_n": 228, "test_n": 231,
                  "test_auc": 0.851, "a_tier_auc": 0.828, "q": Q,
                  "coverage_test": 0.883, "coverage_median20": 0.897,
                  "ood_reference_n": 247},
        "rule": {"kind": "hand3_rankavg", "features": HAND_FEATURES,
                 "test231_auc": 0.807, "calibrated": False,
                 "bands": {"pass>=": 0.66, "revise<=": 0.33, "else": "abstain"},
                 "note": "组合事后选定有选择偏差; 分数经 247 板参考分布近似 CDF 映射, 非概率"},
    }

def rule_score(feats):
    """三特征手写规则分数 0-1(越高越易布通), 未校准。参考分布同 OOD(247 板)。"""
    ref = json.load(open(os.path.join(HERE, "data/ood_reference.json")))["stats"]
    cdfs = []
    for n in HAND_FEATURES:
        st = ref[n]
        v = math.log1p(max(feats.get(n, 0.0), 0.0)) if st["log"] else float(feats.get(n, 0.0))
        z = (v - st["median"]) / st["scale"]
        cdfs.append(1 / (1 + math.exp(-1.702 * z)))  # 正态 CDF 近似
    return round(1 - sum(cdfs) / len(cdfs), 3)

def rule_band(score):
    return "pass" if score >= 0.66 else ("revise" if score <= 0.33 else "abstain")

def load_board(path):
    if os.path.isdir(path) or path.endswith(".epcb2"):
        from eprj3 import parse_eprj3
        return parse_eprj3(path), "eprj3"
    from struct_features import parse_board
    return parse_board(path), "dsn"

def predict(board):
    from struct_features import struct_from_board, rule_features
    from ood import assess as ood_assess
    feats = struct_from_board(board)
    M = json.load(open(os.path.join(HERE, "data/gbm_struct_model.json")))
    F = M["init"]
    for st in M["stumps"]:
        c = M["features"][st["j"]]; v = feats.get(c, 0.0)
        if c in M["log_features"]:
            v = math.log1p(max(v, 0.0))
        F += M["lr"] * (st["lv"] if v <= st["thr"] else st["rv"])
    p = 1 / (1 + math.exp(-F))
    bx = [q[0] for q in board["boundary"]]; by = [q[1] for q in board["boundary"]]
    w_mm = (max(bx) - min(bx)) / 1000; h_mm = (max(by) - min(by)) / 1000
    geo = {"aspect": max(w_mm, h_mm) / max(min(w_mm, h_mm), 1e-9),
           "cell_um": max(w_mm, h_mm) * 1000 / 124}
    return p, feats, ood_assess(feats, geometry=geo), rule_features(board), (w_mm, h_mm)

def hotspots(board, topk=5, grid=16):
    """引脚密度热点格: 位置(mm)+格内引脚数+邻近器件+穿越网络。未校准。"""
    bx = [q[0] for q in board["boundary"]]; by = [q[1] for q in board["boundary"]]
    x0, x1, y0, y1 = min(bx), max(bx), min(by), max(by)
    cw, ch = (x1 - x0) / grid, (y1 - y0) / grid
    cells = {}
    for pin, (x, y) in board["pin_xy"].items():
        i = min(grid - 1, max(0, int((x - x0) / cw))) if cw else 0
        j = min(grid - 1, max(0, int((y - y0) / ch))) if ch else 0
        cells.setdefault((i, j), []).append(pin)
    ranked = sorted(cells.items(), key=lambda kv: -len(kv[1]))[:topk]
    pin_net = {}
    for net, pins in board.get("nets", {}).items():
        for pin in pins:
            pin_net[pin] = net
    out = []
    for (i, j), pins in ranked:
        cx, cy = x0 + (i + .5) * cw, y0 + (j + .5) * ch
        comps = sorted({p.rsplit("-", 1)[0] for p in pins})
        nets = sorted({pin_net[p] for p in pins if p in pin_net})
        out.append({"cell_mm": [round(cx / 1000, 1), round(cy / 1000, 1)],
                    "pins_in_cell": len(pins), "components": comps[:8],
                    "nets": nets[:8]})
    return out

def annotate(path, mode="model"):
    board, fmt = load_board(path)
    return annotate_board(board, fmt, path, mode)

def annotate_board(board, fmt="board", path="<board>", mode="model"):
    if mode not in MODES:
        raise ValueError(f"mode 必须是 {MODES}, 收到 {mode!r}")
    p, feats, ood, rules, (w_mm, h_mm) = predict(board)
    score = rule_score(feats) if mode in ("rule", "both") else None
    pset = "{0,1}" if 1 - Q < p < Q else ("{1}" if p >= Q else "{0}")
    findings = []
    if ood["ood"]:
        pset = "{0,1}"
        findings.append({"id": "ood", "severity": "high", "kind": "out_of_distribution",
            "detail": ood.get("geometry_reason") or "特征超出 OOD 参考分布(247板)",
            "action": "abstain: 不做判定, 交人工或直接高努力布线"})
    if mode == "rule":
        band = rule_band(score)
        if band == "revise":
            findings.append({"id": "low_rule_score", "severity": "high", "kind": "routability_rule",
                "detail": f"手写规则分数 {score:.3f} <= 0.33(未校准, 非概率)",
                "action": "改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑"})
        elif band == "abstain" and not ood["ood"]:
            findings.append({"id": "rule_uncertain", "severity": "medium", "kind": "routability_rule",
                "detail": f"手写规则分数 {score:.3f} 落在中间带, 规则模式弃权",
                "action": "快速档先跑, 失败优先升级高努力; 或切 model 模式复检"})
    elif pset == "{0}":
        findings.append({"id": "low_p", "severity": "high", "kind": "routability",
            "detail": f"快速档布通概率 p={p:.3f}, 预测集 {{0}}",
            "action": "改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑"})
    elif pset == "{0,1}" and not ood["ood"]:
        findings.append({"id": "uncertain", "severity": "medium", "kind": "routability",
            "detail": f"p={p:.3f} 落在共形不确定带, 预测集 {{0,1}} 弃权",
            "action": "快速档先跑, 失败优先升级高努力; 或先疏散热点再复检"})
    agreement = None
    if mode == "both":
        band = rule_band(score)
        model_band = "pass" if pset == "{1}" else ("revise" if pset == "{0}" else "abstain")
        agreement = "agree" if band == model_band else "disagree"
        if agreement == "disagree" and band != "abstain" and model_band != "abstain":
            findings.append({"id": "rule_disagree", "severity": "medium", "kind": "rule_vs_model",
                "detail": f"手写规则分数 {score:.3f}({band}) 与模型判定 {model_band} 相反",
                "action": "以模型共形判定为准; 规则分歧提示特征分布或规则失明, 人工看一眼热点"})
    if not rules.get("rule_known"):
        findings.append({"id": "rule_unknown", "severity": "medium", "kind": "rules",
            "detail": "未读到设计规则, 模型对规则失明",
            "action": "画板 AI 补报线宽/间距/过孔, 或确认规则不严于 0.45mm pitch 假设"})
    elif rules.get("rule_pitch_ratio_vs_model") and rules["rule_pitch_ratio_vs_model"] > 1.2:
        findings.append({"id": "rule_tight", "severity": "medium", "kind": "rules",
            "detail": f"规则 pitch 比模型容量假设严 {rules['rule_pitch_ratio_vs_model']:.2f} 倍",
            "action": "实际可布通性低于 p, 考虑放宽规则或预留通道"})
    for k, h in enumerate(hotspots(board)):
        if k == 0 or h["pins_in_cell"] >= 8:
            findings.append({"id": f"hotspot_{k}", "severity": "medium" if k else "high",
                "kind": "congestion_hotspot_uncalibrated",
                "detail": f"引脚密度热点格 {h['cell_mm']}mm, 格内 {h['pins_in_cell']} 引脚(未校准, 只标位置)",
                **h,
                "action": f"疏散 {','.join(h['components'][:4])} 周边器件或给穿越网络留通道"})
    if mode == "rule":
        verdict = "abstain" if ood["ood"] else rule_band(score)
    else:
        verdict = "abstain" if ood["ood"] else ("pass" if pset == "{1}" else ("revise" if pset == "{0}" else "abstain"))
    return {"schema": SCHEMA, "contract": contract(mode, "pRoute qc_agent.py"),
            "mode": mode, "abstain": verdict == "abstain",
            "input": path, "format": fmt,
            "board_mm": [round(w_mm, 1), round(h_mm, 1)],
            "components": len(board["places"]), "pins": len(board["pin_xy"]),
            "p_fast_success": None if mode == "rule" else round(p, 3),
            "conformal_set": None if mode == "rule" else pset, "q": Q,
            "rule_score": score, "rule_agreement": agreement,
            "coverage_test": 0.883, "coverage_median20": 0.897,
            "ood": ood, "rule_features": rules, "findings": findings,
            "verdict": verdict,
            "next": {"pass": "放行快速档布线", "revise": "画板 AI 按 findings 修改后调 recheck",
                     "abstain": "交人工或直接高努力, p 仅供参考"}[verdict],
            "caliber": "p=FreeRouting 快速档布通概率(千板版 train462, test AUC 0.851), "
                       "非嘉立创布通保证; 热点未校准只标位置"}

def recheck(prev, path, mode=None):
    cur = annotate(path, mode or prev.get("mode", "model"))
    prev_ids = {f["id"] for f in prev.get("findings", [])}
    cur_ids = {f["id"] for f in cur["findings"]}
    p_delta = (round(cur["p_fast_success"] - prev["p_fast_success"], 3)
               if cur["p_fast_success"] is not None and prev.get("p_fast_success") is not None else None)
    score_delta = (round(cur["rule_score"] - prev["rule_score"], 3)
                   if cur.get("rule_score") is not None and prev.get("rule_score") is not None else None)
    gate = ("reject" if (p_delta is not None and p_delta < 0) else
            "accept" if (p_delta is not None and p_delta > 0) else "hold")
    return {"schema": SCHEMA, "contract": cur["contract"], "mode": cur["mode"],
            "preview_gate": gate,
            "gate_note": "预览门禁: p 变差 reject 不保留改版, p 上涨 accept, 不变/无 p hold 交人工",
            "recheck": True, "abstain": cur["abstain"],
            "p_before": prev.get("p_fast_success"), "p_after": cur["p_fast_success"],
            "p_delta": p_delta,
            "rule_score_before": prev.get("rule_score"), "rule_score_after": cur.get("rule_score"),
            "rule_score_delta": score_delta,
            "verdict_before": prev.get("verdict"), "verdict_after": cur["verdict"],
            "findings_resolved": sorted(prev_ids - cur_ids),
            "findings_new": sorted(cur_ids - prev_ids),
            "findings_remaining": sorted(cur_ids & prev_ids),
            "current": cur}

def main():
    args = sys.argv[1:]
    mode = "model"
    if "--mode" in args:
        i = args.index("--mode"); mode = args[i + 1]; del args[i:i + 2]
    if mode not in MODES:
        print(f"--mode 必须是 {MODES}"); return 2
    ci = "--ci" in args
    if ci: args.remove("--ci")
    if len(args) >= 2 and args[0] == "annotate":
        r = annotate(args[1], mode)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if ci: return {"pass": 0, "revise": 1, "abstain": 2}[r["verdict"]]
    elif len(args) >= 3 and args[0] == "recheck":
        prev = json.load(open(args[1]))
        r = recheck(prev, args[2], mode if "--mode" in sys.argv else None)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if ci: return {"accept": 0, "reject": 1, "hold": 2}[r["preview_gate"]]
    else:
        print(__doc__); return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
