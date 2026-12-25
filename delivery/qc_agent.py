#!/usr/bin/env python3
"""pRoute 质检层 Agent 接口: AI 画板 -> pRoute 标注 -> AI 改 -> pRoute 复检。

定位(2026-12-25 HK): 不是画板工具, 是画板 AI 的质检员。
「ai画出来我们标注最可能有问题的地方，ai再检查」。

协议(确定性判定, LLM 只解释不判定):
  annotate <board.dsn|工程.eprj3目录>   输出标注 JSON: 判定 + 问题清单
  recheck  <旧标注.json> <新板>          输出差分: p 变化/问题增减/是否放行
画板 AI 读 findings[].action 修改布局, 改完调 recheck; verdict=pass 放行,
revise 继续改, abstain(OOD/不确定) 交人工或直接高努力布线, 不硬判。

findings 来源全部确定性: 共形预测集、OOD、规则失明/规则 pitch、
拥塞热点格(引脚密度 top 格 + 邻近器件 + 穿越网络)。
器件级热点未校准, 只标位置不给概率, 明说。
"""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
Q = 0.6734
SCHEMA = "proute-qc/1"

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

def annotate(path):
    board, fmt = load_board(path)
    return annotate_board(board, fmt, path)

def annotate_board(board, fmt="board", path="<board>"):
    p, feats, ood, rules, (w_mm, h_mm) = predict(board)
    pset = "{0,1}" if 1 - Q < p < Q else ("{1}" if p >= Q else "{0}")
    findings = []
    if ood["ood"]:
        pset = "{0,1}"
        findings.append({"id": "ood", "severity": "high", "kind": "out_of_distribution",
            "detail": ood.get("geometry_reason") or "特征超出 OOD 参考分布(247板)",
            "action": "abstain: 不做判定, 交人工或直接高努力布线"})
    if pset == "{0}":
        findings.append({"id": "low_p", "severity": "high", "kind": "routability",
            "detail": f"快速档布通概率 p={p:.3f}, 预测集 {{0}}",
            "action": "改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑"})
    elif pset == "{0,1}" and not ood["ood"]:
        findings.append({"id": "uncertain", "severity": "medium", "kind": "routability",
            "detail": f"p={p:.3f} 落在共形不确定带, 预测集 {{0,1}} 弃权",
            "action": "快速档先跑, 失败优先升级高努力; 或先疏散热点再复检"})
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
                "kind": "congestion_hotspot_uncalibrated", **h,
                "action": f"疏散 {','.join(h['components'][:4])} 周边器件或给穿越网络留通道"})
    verdict = "abstain" if ood["ood"] else ("pass" if pset == "{1}" else "revise")
    return {"schema": SCHEMA, "input": path, "format": fmt,
            "board_mm": [round(w_mm, 1), round(h_mm, 1)],
            "components": len(board["places"]), "pins": len(board["pin_xy"]),
            "p_fast_success": round(p, 3), "conformal_set": pset, "q": Q,
            "coverage_test": 0.870, "coverage_median20": 0.903,
            "ood": ood, "rule_features": rules, "findings": findings,
            "verdict": verdict,
            "next": {"pass": "放行快速档布线", "revise": "画板 AI 按 findings 修改后调 recheck",
                     "abstain": "交人工或直接高努力, p 仅供参考"}[verdict],
            "caliber": "p=FreeRouting 快速档布通概率(千板版 train462, test AUC 0.839), "
                       "非嘉立创布通保证; 热点未校准只标位置"}

def recheck(prev, path):
    cur = annotate(path)
    prev_ids = {f["id"] for f in prev.get("findings", [])}
    cur_ids = {f["id"] for f in cur["findings"]}
    return {"schema": SCHEMA, "mode": "recheck",
            "p_before": prev.get("p_fast_success"), "p_after": cur["p_fast_success"],
            "p_delta": round(cur["p_fast_success"] - prev.get("p_fast_success", 0), 3),
            "verdict_before": prev.get("verdict"), "verdict_after": cur["verdict"],
            "findings_resolved": sorted(prev_ids - cur_ids),
            "findings_new": sorted(cur_ids - prev_ids),
            "findings_remaining": sorted(cur_ids & prev_ids),
            "current": cur}

def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "annotate":
        print(json.dumps(annotate(sys.argv[2]), ensure_ascii=False, indent=1))
    elif len(sys.argv) >= 4 and sys.argv[1] == "recheck":
        prev = json.load(open(sys.argv[2]))
        print(json.dumps(recheck(prev, sys.argv[3]), ensure_ascii=False, indent=1))
    else:
        print(__doc__); return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
