#!/usr/bin/env python3
"""多厂商兼容验证: 同一 pRoute 版本(qc_agent proute-qc/1 千板版) 同一样例
examples/sample.dsn, 不同厂商模型按 findings 给移位 JSON, 确定性应用后复检。
通过口径(预先定): HTTP 200 且输出可解析 JSON 数组且 >=1 个移位被应用且复检完成。
p 涨跌不作通过条件(单板演示非统计结论), 只记录。失败记不删。
用法: python3 run_multivendor.py [model ...]  结果追加写 results.json
"""
import json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
DEL = os.path.dirname(HERE)
sys.path.insert(0, DEL)
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board

HELPER = os.path.expanduser("~/workspace/custom-connectors/custom.teamorouter/bin/teamorouter.py")
VENDORS = {
 "claude-sonnet-5-6": ("Anthropic", "paid"),
 "gemini-4-hydrogen-free": ("Google", "free"),
 "glm-5.3-flash-free": ("智谱 GLM", "free"),
 "deepseek-flash-free": ("DeepSeek", "free"),
 "gpt-5.4-mini": ("OpenAI", "paid-low"), "gpt-5.4": ("OpenAI", "paid"),
 "grok-4.6": ("xAI", "paid"),
 "qwen3.7-flash": ("阿里 Qwen", "paid-low"),
 "kimi-k3": ("Moonshot Kimi", "paid"),
 "doubao-seed-2.1-lite": ("字节豆包", "paid-low"),
 "minimax-m3.1-flash": ("MiniMax", "paid-low"),
 "deepseek-v4-flash": ("DeepSeek", "paid-low"),
 "glm-5.3-flash": ("智谱 GLM", "paid-low"),
}

def ask(model, prompt):
    t0 = time.time()
    try:
        out = subprocess.run(["python3", HELPER, "chat", model, prompt, "4000"],
                             capture_output=True, text=True, timeout=300)
        lines = out.stdout.strip().splitlines()
        usage, body = {}, []
        for ln in lines[1:]:
            if ln.startswith("USAGE "):
                try: usage = json.loads(ln[6:])
                except Exception: pass
            else: body.append(ln)
        return (lines[0] if lines else "?"), "\n".join(body), usage, round(time.time()-t0,1)
    except Exception as e:
        return "error", repr(e), {}, round(time.time()-t0,1)

def main():
    models = [a for a in sys.argv[1:] if not a.startswith("--")] or list(VENDORS)
    board = parse_board(os.path.join(DEL, "examples/sample.dsn"))
    before = annotate_board(board, "dsn", "examples/sample.dsn")
    comps = {k: [round(v[1]/1000,1), round(v[2]/1000,1)] for k,v in board["places"].items()}
    prompt = ("你是画板 AI。pRoute 质检层标注了一块 60x40mm、24 器件(U1-U24, SOIC8)PCB 的问题:\n"
        + json.dumps({"p_fast_success": before["p_fast_success"], "verdict": before["verdict"],
                      "findings": before["findings"]}, ensure_ascii=False)
        + "\n器件坐标 mm: " + json.dumps(comps)
        + "\n按 findings 疏散拥塞热点、缩短穿越网络, 给出移位方案。只输出 JSON 数组, "
          "元素 {\"comp\":\"U1\",\"dx_mm\":1.5,\"dy_mm\":-2.0}, 最多 8 个, 单次移位不超过 15mm, "
          "移后仍在板内(距边>=3mm)。不要解释。")
    path = os.path.join(HERE, "results.json")
    doc = json.load(open(path)) if os.path.exists(path) else {
        "schema": "proute-multivendor-compat/1", "date": "2026-12-29",
        "proute_version": "qc_agent.py proute-qc/1 千板版 AUC0.851 q0.6879",
        "sample": "examples/sample.dsn 24器件 60x40mm",
        "command": "python3 qc_agent.py annotate examples/sample.dsn -> 模型按 findings 给移位 JSON -> apply_moves 确定性应用 -> annotate_board 复检",
        "pass_criterion": "HTTP200 且 JSON 数组可解析且 >=1 移位应用且复检完成; p 涨跌只记录不作通过条件",
        "before": {k: before[k] for k in ("p_fast_success","conformal_set","verdict")},
        "results": []}
    done = {r["model"] for r in doc["results"]}
    for model in models:
        if model in done and "--rerun" not in sys.argv:
            print(model, "skip done"); continue
        vendor, tier = VENDORS.get(model, ("?", "?"))
        status, text, usage, secs = ask(model, prompt)
        m = re.search(r"\[.*\]", text, re.S)
        try: moves = json.loads(m.group(0)) if m else []
        except Exception: moves = []
        if not isinstance(moves, list): moves = []
        new_board, applied, rejected = apply_moves(board, moves)
        after = annotate_board(new_board, "dsn", "examples/sample.dsn+model-moves")
        passed = (str(status) == "200" and len(applied) >= 1)
        row = {"vendor": vendor, "model": model, "cost_tier": tier,
               "http_status": status, "seconds": secs, "usage": usage,
               "moves_proposed": len(moves), "moves_applied": len(applied),
               "moves_rejected": len(rejected),
               "p_before": before["p_fast_success"], "p_after": after["p_fast_success"],
               "p_delta": round(after["p_fast_success"]-before["p_fast_success"],3),
               "verdict_before": before["verdict"], "verdict_after": after["verdict"],
               "pass": passed,
               "fail_reason": None if passed else ("http "+str(status) if str(status)!="200" else "无可应用移位/输出不可解析"),
               "raw_excerpt": text[:300]}
        doc["results"].append(row)
        json.dump(doc, open(path,"w"), ensure_ascii=False, indent=1)
        print(json.dumps({k: row[k] for k in ("vendor","model","http_status","pass","p_before","p_after","moves_applied","usage")}, ensure_ascii=False), flush=True)
    print("wrote", path)

if __name__ == "__main__":
    main()
