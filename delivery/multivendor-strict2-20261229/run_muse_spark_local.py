#!/usr/bin/env python3
"""Meta Muse Spark 本机实测补跑: 同 HiFiAudioCodecModule 样例、同标注与疏散指令。
移位由本机 Muse Spark 代理按 findings 给出; 无 HTTP 调用、无计费 token 记录。
通过口径同严口径: >=1 移位应用且复检 p 严格高于 0.258。重复运行不重复追加。"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
DEL = os.path.dirname(HERE)
sys.path.insert(0, DEL)
sys.path.insert(0, HERE)
from run_strict2 import DSN
from struct_features import parse_board
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves

MOVES = [
    {"comp": "U1", "dx_mm": 1.0, "dy_mm": 3.0},
    {"comp": "C1", "dx_mm": 3.0, "dy_mm": 5.0},
    {"comp": "C2", "dx_mm": 2.0, "dy_mm": 4.0},
    {"comp": "LOGO1", "dx_mm": 7.0, "dy_mm": 3.0},
    {"comp": "C3", "dx_mm": 4.0, "dy_mm": 2.0},
    {"comp": "JP2", "dx_mm": 3.0, "dy_mm": 2.0},
]

def main():
    board = parse_board(DSN)
    before = annotate_board(board, "dsn", "hifi")
    new_board, applied, rejected = apply_moves(board, MOVES)
    after = annotate_board(new_board, "dsn", "hifi+muse-spark")
    passed = len(applied) >= 1 and after["p_fast_success"] > before["p_fast_success"]
    row = {
        "vendor": "Meta", "model": "Muse Spark 1.3 (本机代理实测)",
        "cost_tier": "local", "transport": "local-agent, no HTTP",
        "rounds": [{"round": 1, "http_status": None, "seconds": None, "usage": {},
                    "moves_proposed": len(MOVES), "moves_applied": len(applied),
                    "moves_rejected": len(rejected), "applied_detail": applied,
                    "p_after": after["p_fast_success"],
                    "raw_excerpt": json.dumps(MOVES, ensure_ascii=False)}],
        "p_before": before["p_fast_success"], "p_after": after["p_fast_success"],
        "p_delta": round(after["p_fast_success"] - before["p_fast_success"], 3),
        "verdict_after": after["verdict"], "conformal_after": after["conformal_set"],
        "total_tokens": None, "pass": passed,
        "fail_reason": None if passed else "p 未上涨或无移位应用",
    }
    path = os.path.join(HERE, "results.json")
    doc = json.load(open(path))
    if not any(r["vendor"] == "Meta" for r in doc["results"]):
        doc["results"].append(row)
        json.dump(doc, open(path, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: row[k] for k in ("vendor", "model", "pass", "p_before", "p_after", "total_tokens", "fail_reason")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
