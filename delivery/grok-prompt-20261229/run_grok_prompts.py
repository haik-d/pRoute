#!/usr/bin/env python3
"""Grok 直连 API 改布局提示词多版对比 2026-12-29。
背景: 插件里 qwen 改完 p 反降 (0.625->0.557), HK 问是不是提示词不好, 让多测找 p 涨版本, 并给了 Grok API 试。
样例同严口径 HiFiAudioCodecModule p=0.258; 最优版再到 oasis p=0.298 复核防过拟合单板。
通过口径同严口径: JSON 可解析 + >=1 移位应用 + 复检 p 严格上涨。失败记不删。
凭证走 custom.grok 连接器 dynamic_credentials, 不落盘不打印。
"""
import json, math, os, re, sys, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response
HERE = os.path.dirname(os.path.abspath(__file__))
DEL = os.path.dirname(HERE)
sys.path.insert(0, DEL)
sys.path.insert(0, os.path.join(DEL, "multivendor-strict2-20261229"))
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board
import run_strict2 as S2

DSN_HIFI = S2.DSN
DSN_OASIS = os.path.join(DEL, "../experiments/expand1000_2026-12-25/dsn_new/dsn_local294/corpus__justbuchanan__oasis__pcb.dsn")

def ask(model, prompt):
    t0 = time.time()
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
               "max_tokens": 8000, "reasoning_effort": "low"}
    req = urllib.request.Request("https://api.x.ai/v1/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, "custom.grok", allowed_hosts=["api.x.ai"])
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a): raise RuntimeError("redirect refused")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=300) as r:
            out = read_json_response(r); status = r.status
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:500], {}, round(time.time()-t0, 1)
    except Exception as e:
        return "error", repr(e), {}, round(time.time()-t0, 1)
    text = ""
    try: text = out["choices"][0]["message"]["content"] or ""
    except Exception: text = json.dumps(out)[:500]
    return status, text, out.get("usage", {}), round(time.time()-t0, 1)

def strip_guidance(prompt):
    return re.sub(r"pRoute 具体疏散指令.*?禁止:.*?\n", "", prompt, flags=re.S)

def variant_prompt(name, board, ann):
    base = S2.build_prompt(board, ann, [])
    if name == "A-generic":
        return strip_guidance(base)
    if name == "B-guidance":
        return base
    if name == "C-guidance-checklist":
        return base + ("\n输出前逐项自检(不要把自检写出来): 1) 只移指令点名的 6 个器件, 其余不动; "
            "2) 每个移位 dy 在 +2..+6, dx 在 0..+5(LOGO1 +6..+10); "
            "3) 六个移位向量两两不同, 至少差 1mm, 不要堆到一处; "
            "4) 移后每个器件离热点更远, 且不与任何器件中心距小于 3mm; "
            "5) 不合格的移位直接删掉, 宁可只输出 3-4 个。")
    if name == "D-conservative":
        return base + ("\n保守版: 只移 4 个器件, 单轴移位 1-3mm, dy 为正。"
            "小步疏散, 不要大移, 不要移指令外的器件。")
    if name == "E-candidates-range":
        hs = [f for f in ann["findings"] if f["id"].startswith("hotspot")]
        hx, hy = hs[0]["cell_mm"] if hs else (0, 0)
        near = sorted(board["places"].items(),
                      key=lambda kv: math.hypot(kv[1][1]/1000-hx, kv[1][2]/1000-hy))[:8]
        cand = []
        for c, v in near:
            px, py = v[1]/1000, v[2]/1000
            cand.append({"comp": c, "from_mm": [round(px,1), round(py,1)],
                         "dx_mm_range": [0, 5], "dy_mm_range": [2, 6],
                         "stagger_hint_mm": [2,3,4,5,6,3,4,5][len(cand)]})
        return strip_guidance(base) + (
            f"\n疏散计划(确定性生成): 主热点 [{hx},{hy}]mm, 朝引脚最少象限摊开。"
            "只许移 candidates, dx/dy 必须落在各自 range 内, 按 stagger_hint_mm 错开距离, "
            "不许同一向量堆叠, 移后离热点更远, 不进热点 3mm 半径内。"
            "candidates: " + json.dumps(cand, ensure_ascii=False))
    raise ValueError(name)

def run_one(model, variant, dsn, label):
    board = parse_board(dsn)
    before = annotate_board(board, "dsn", label)
    prompt = variant_prompt(variant, board, before)
    status, text, usage, secs = ask(model, prompt)
    m = re.search(r"\[.*\]", text, re.S)
    try: moves = json.loads(m.group(0)) if m else []
    except Exception: moves = []
    if not isinstance(moves, list): moves = []
    new_board, applied, rejected = apply_moves(board, moves)
    after = annotate_board(new_board, "dsn", label+"+grok")
    row = {"model": model, "variant": variant, "board": label, "http": status,
           "seconds": secs, "usage": usage, "prompt_chars": len(prompt),
           "moves_proposed": len(moves), "moves_applied": len(applied),
           "moves_rejected": len(rejected), "applied_detail": applied,
           "p_before": before["p_fast_success"], "p_after": after["p_fast_success"],
           "p_delta": round(after["p_fast_success"]-before["p_fast_success"], 3),
           "pass": bool(str(status)=="200" and len(applied)>=1
                        and after["p_fast_success"] > before["p_fast_success"]),
           "raw_excerpt": text[:400]}
    print(model, variant, label, status, "applied", len(applied),
          "p", row["p_before"], "->", row["p_after"],
          "PASS" if row["pass"] else "fail", secs, "s", flush=True)
    return row

def main():
    rows = []
    for variant in ["A-generic", "B-guidance", "C-guidance-checklist",
                    "D-conservative", "E-candidates-range"]:
        rows.append(run_one("grok-4.6", variant, DSN_HIFI, "hifi"))
    rows.append(run_one("grok-4.7", "C-guidance-checklist", DSN_HIFI, "hifi"))
    best = max([r for r in rows if r["model"]=="grok-4.6"], key=lambda r: r["p_delta"])
    print("best grok-4.6 variant:", best["variant"], best["p_delta"], flush=True)
    rows.append(run_one("grok-4.6", best["variant"], DSN_OASIS, "oasis"))
    rows.append(run_one("grok-4.6", "A-generic", DSN_OASIS, "oasis"))
    doc = {"date": "2026-12-29", "api": "api.x.ai direct custom.grok",
           "pass_criterion": "JSON可解析+>=1移位应用+复检p严格上涨",
           "rows": rows}
    path = os.path.join(HERE, "results.json")
    json.dump(doc, open(path, "w"), ensure_ascii=False, indent=1)
    print("wrote", path)

if __name__ == "__main__":
    main()
