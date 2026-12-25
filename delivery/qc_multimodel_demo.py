#!/usr/bin/env python3
"""质检层多模型交叉验演示: AI 画 -> pRoute 标注 -> 多模型按标注改 -> pRoute 复检.

每家模型只收到 findings + 器件坐标表(文本), 返回移位 JSON; 本脚本确定性
钳制/应用移位(板内、单次<=15mm), 用 qc_agent 复检 p 与 findings 差分.
模型不进判定链, p 变化由确定性模型算. 付费调用量: 每家 1 次, max_tokens 4000.
用法: python3 qc_multimodel_demo.py [model ...]  结果写 data/qc_multimodel_demo.json
"""
import copy, json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from qc_agent import annotate_board
from struct_features import parse_board

HELPER = os.path.expanduser("~/workspace/custom-connectors/custom.teamorouter/bin/teamorouter.py")
DEFAULT_MODELS = ["deepseek-flash-free", "gemini-4-hydrogen-free",
                  "glm-5.3-flash-free", "claude-sonnet-5-6"]

def ask(model, prompt):
    out = subprocess.run(["python3", HELPER, "chat", model, prompt, "4000"],
                         capture_output=True, text=True, timeout=300)
    lines = out.stdout.strip().splitlines()
    usage = {}
    body = []
    for ln in lines[1:]:
        if ln.startswith("USAGE "):
            try: usage = json.loads(ln[6:])
            except Exception: pass
        else: body.append(ln)
    return (lines[0] if lines else "?"), "\n".join(body), usage

def apply_moves(board, moves):
    b = copy.deepcopy(board); applied, rejected = [], []
    bx = [q[0] for q in b["boundary"]]; by = [q[1] for q in b["boundary"]]
    for m in moves if isinstance(moves, list) else []:
        comp = str(m.get("comp", ""))
        if comp not in b["places"]:
            rejected.append({"move": m, "why": "unknown comp"}); continue
        dx = max(-15000, min(15000, float(m.get("dx_mm", 0)) * 1000))
        dy = max(-15000, min(15000, float(m.get("dy_mm", 0)) * 1000))
        img, x, y, side, rot = b["places"][comp]
        nx, ny = x + dx, y + dy
        if not (min(bx) + 3000 <= nx <= max(bx) - 3000 and min(by) + 3000 <= ny <= max(by) - 3000):
            rejected.append({"move": m, "why": "out of board"}); continue
        b["places"][comp] = (img, nx, ny, side, rot)
        for pin in list(b["pin_xy"]):
            if pin.rsplit("-", 1)[0] == comp:
                px, py = b["pin_xy"][pin]; b["pin_xy"][pin] = (px + dx, py + dy)
        applied.append({"comp": comp, "dx_mm": dx / 1000, "dy_mm": dy / 1000})
    return b, applied, rejected

def main():
    models = sys.argv[1:] or DEFAULT_MODELS
    board = parse_board(os.path.join(HERE, "examples/sample.dsn"))
    before = annotate_board(board, "dsn", "examples/sample.dsn")
    comps = {k: [round(v[1] / 1000, 1), round(v[2] / 1000, 1)] for k, v in board["places"].items()}
    prompt = (
        "你是画板 AI。pRoute 质检层标注了一块 60x40mm、24 器件(U1-U24, SOIC8)PCB 的问题:\n"
        + json.dumps({"p_fast_success": before["p_fast_success"], "verdict": before["verdict"],
                      "findings": before["findings"]}, ensure_ascii=False)
        + "\n器件坐标 mm: " + json.dumps(comps)
        + "\n按 findings 疏散拥塞热点、缩短穿越网络, 给出移位方案。只输出 JSON 数组, "
          "元素 {\"comp\":\"U1\",\"dx_mm\":1.5,\"dy_mm\":-2.0}, 最多 8 个, 单次移位不超过 15mm, "
          "移后仍在板内(距边>=3mm)。不要解释。")
    results = []
    for model in models:
        status, text, usage = ask(model, prompt)
        m = re.search(r"\[.*\]", text, re.S)
        try: moves = json.loads(m.group(0)) if m else []
        except Exception: moves = []
        new_board, applied, rejected = apply_moves(board, moves)
        after = annotate_board(new_board, "dsn", "examples/sample.dsn+model-moves")
        prev_ids = {f["id"] for f in before["findings"]}
        cur_ids = {f["id"] for f in after["findings"]}
        row = {"model": model, "http_status": status, "usage": usage,
               "moves_proposed": len(moves) if isinstance(moves, list) else 0,
               "moves_applied": applied, "moves_rejected": rejected,
               "p_before": before["p_fast_success"], "p_after": after["p_fast_success"],
               "p_delta": round(after["p_fast_success"] - before["p_fast_success"], 3),
               "verdict_before": before["verdict"], "verdict_after": after["verdict"],
               "findings_resolved": sorted(prev_ids - cur_ids),
               "findings_new": sorted(cur_ids - prev_ids)}
        results.append(row)
        print(json.dumps(row, ensure_ascii=False))
    out = {"schema": "proute-qc-multimodel-demo/1", "board": "examples/sample.dsn (24 comp, 60x40mm)",
           "note": "模型只提移位, 判定与 p 由确定性 qc_agent 算; 单板演示非统计结论",
           "before": {k: before[k] for k in ("p_fast_success", "conformal_set", "verdict", "findings")},
           "results": results}
    path = os.path.join(HERE, "data/qc_multimodel_demo.json")
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)
    print("wrote", path)

if __name__ == "__main__":
    main()
