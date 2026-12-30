#!/usr/bin/env python3
"""DeepSeek (temp key via env DS_KEY only) on calibrated / docking-set prompts.

Variants per board:
- greedy-calibrated: plugin buildEvacuationPlan with preview calibration
  (uncalibrated boards fall back to wide plan, as in plugin).
- docking-v2-robust: wide plan narrowed +-0.4mm around docking v2 robust set.
- docking-v1-peak (hifi only): narrowed around docking v1 centre-peak set
  (centre p 0.633, robust 0.275) to test spike-set following.
Pass: HTTP 200 + >=1 move applied + recheck p strictly up (annotate frame).
"""
import json, os, re, subprocess, sys, time, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); DEL = os.path.dirname(HERE); ROOT = os.path.dirname(DEL)
sys.path.insert(0, DEL)
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board
sys.path.insert(0, os.path.join(DEL, "prompt-iterate-20261230"))
from run_iterate import BOARDS, plugin_board, node_validate

DOCK = {  # from delivery/docking-pose-20261230/results{,2}.json
    "hifi": {"v2": [{"id": "JP2", "dx_mm": 2, "dy_mm": 2.4}],
             "v1peak": [{"id": "U1", "dx_mm": 2, "dy_mm": 3.2},
                        {"id": "JP2", "dx_mm": 2, "dy_mm": 2.4}]},
    "oasis": {"v2": [{"id": "R12", "dx_mm": -0.47, "dy_mm": -5}]},
    "sample": {"v2": [{"id": "U7", "dx_mm": -5.31, "dy_mm": 0}]},
}
PLAN = [("hifi", "greedy-calibrated", 3), ("hifi", "docking-v2-robust", 2),
        ("hifi", "docking-v1-peak", 2), ("oasis", "greedy-calibrated", 2),
        ("oasis", "docking-v2-robust", 2), ("sample", "greedy-calibrated", 2),
        ("sample", "docking-v2-robust", 2)]

def node_plan_prompt(pb, ann, calibrated):
    inp = {"board": pb, "ann": {"p_fast_success": ann["p_fast_success"],
           "conformal_set": ann["conformal_set"], "verdict": ann["verdict"],
           "findings": ann["findings"]}, "calibrated": calibrated}
    js = f"""
const ai=require({json.dumps(os.path.join(ROOT,'plugin/src/ai.js'))});
const pr=require({json.dumps(os.path.join(ROOT,'plugin/src/predict.js'))});
const model=require({json.dumps(os.path.join(DEL,'data/gbm_struct_model.json'))});
let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{{const o=JSON.parse(d);
const plan=o.calibrated?ai.buildEvacuationPlan(o.board,o.ann,pr.predict,model)
                        :ai.buildEvacuationPlan(o.board,o.ann);
console.log(JSON.stringify({{prompt:ai.buildAiPrompt(o.board,o.ann,plan),plan}}));}});"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(inp),
                         capture_output=True, text=True, timeout=120)
    if out.returncode: raise RuntimeError(out.stderr)
    return json.loads(out.stdout)

def node_prompt_only(pb, ann, plan):
    inp = {"board": pb, "ann": {"p_fast_success": ann["p_fast_success"],
           "conformal_set": ann["conformal_set"], "verdict": ann["verdict"],
           "findings": ann["findings"]}, "plan": plan}
    js = f"""
const ai=require({json.dumps(os.path.join(ROOT,'plugin/src/ai.js'))});
let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{{const o=JSON.parse(d);
console.log(JSON.stringify({{prompt:ai.buildAiPrompt(o.board,o.ann,o.plan)}}));}});"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(inp),
                         capture_output=True, text=True, timeout=60)
    if out.returncode: raise RuntimeError(out.stderr)
    return json.loads(out.stdout)["prompt"]

def narrow(plan, moves, p_before, p_sim):
    by = {m["id"]: m for m in moves}
    cands = []
    for c in plan["candidates"]:
        if c["id"] not in by: continue
        m = by[c["id"]]
        nr = lambda v, r: [round(max(r[0], v - 0.4), 2), round(min(r[1], v + 0.4), 2)]
        cands.append({**c, "dx_mm_range": nr(m["dx_mm"], c["dx_mm_range"]),
                      "dy_mm_range": nr(m["dy_mm"], c["dy_mm_range"]),
                      "stagger_hint_mm": round((m["dx_mm"]**2 + m["dy_mm"]**2) ** .5, 1),
                      "simulated_move_mm": [m["dx_mm"], m["dy_mm"]]})
    plan = {**plan, "candidates": cands, "max_moves": len(cands),
            "preview": {"p_before": p_before, "p_after_simulated": p_sim, "moves": moves}}
    return plan

def ask_ds(prompt):
    key = os.environ["DS_KEY"]
    payload = {"model": "deepseek-flash",
               "messages": [{"role": "system", "content": "你只输出 JSON 数组，不解释。"},
                            {"role": "user", "content": prompt}],
               "max_tokens": 2000, "temperature": 0.2,
               "thinking": {"type": "disabled"}}
    req = urllib.request.Request("https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.load(r); st = r.status
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:300], {}, round(time.time() - t0, 1)
    return st, out["choices"][0]["message"].get("content") or "", out.get("usage", {}), round(time.time() - t0, 1)

def balance():
    req = urllib.request.Request("https://api.deepseek.com/user/balance",
        headers={"Authorization": "Bearer " + os.environ["DS_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except Exception as e: return {"error": str(e)}

def main():
    rows = []
    bal0 = balance(); print("balance_before", json.dumps(bal0, ensure_ascii=False), flush=True)
    for board_name, variant, reps in PLAN:
        b = parse_board(BOARDS[board_name]); before = annotate_board(b, "dsn", board_name)
        pb = plugin_board(b)
        if variant == "greedy-calibrated":
            np_ = node_plan_prompt(pb, before, True); plan, prompt = np_["plan"], np_["prompt"]
        else:
            np_ = node_plan_prompt(pb, before, False)
            key = "v2" if variant == "docking-v2-robust" else "v1peak"
            # plugin-frame simulated p (docking report frame), not annotate frame
            p_sim = {"hifi": 0.415 if key == "v2" else 0.633,
                     "oasis": 0.330, "sample": 0.333}[board_name]
            p_sim_before = {"hifi": 0.287, "oasis": 0.330, "sample": 0.333}[board_name]
            plan = narrow(np_["plan"], DOCK[board_name][key], p_sim_before, p_sim)
            prompt = node_prompt_only(pb, before, plan)
        for rep in range(1, reps + 1):
            st, text, usage, secs = ask_ds(prompt)
            m = re.search(r"\[.*\]", text, re.S)
            try: moves = json.loads(m.group(0)) if m else []
            except Exception: moves = []
            if not isinstance(moves, list): moves = []
            val = node_validate(pb, plan, moves)
            pmoves = [{"comp": a["designator"], "dx_mm": a["dx_mm"], "dy_mm": a["dy_mm"]}
                      for a in val["applied"]]
            nb, applied, rejected = apply_moves(b, pmoves)
            after = annotate_board(nb, "dsn", board_name + "+moves")
            row = {"provider": "deepseek-direct-tempkey", "model": "deepseek-flash",
                   "board": board_name, "variant": variant, "rep": rep, "http": st,
                   "seconds": secs, "usage": usage,
                   "plan_candidates": [c["designator"] for c in plan["candidates"]],
                   "plan_preview": plan.get("preview"),
                   "moves_proposed": len(moves), "moves_validated": len(val["applied"]),
                   "moves_applied": len(applied), "rejected": val["rejected"],
                   "applied_detail": applied,
                   "p_before": before["p_fast_success"], "p_after": after["p_fast_success"],
                   "pass": bool(st == 200 and len(applied) >= 1
                                and after["p_fast_success"] > before["p_fast_success"]),
                   "raw_excerpt": text[:400]}
            rows.append(row)
            print(board_name, variant, rep, st, "applied", len(applied),
                  "p", row["p_before"], "->", row["p_after"],
                  "PASS" if row["pass"] else "fail", secs, "s", flush=True)
    bal1 = balance(); print("balance_after", json.dumps(bal1, ensure_ascii=False), flush=True)
    doc = {"date": "2026-12-30", "note": "temp key env only, not stored; thinking disabled; temp 0.2",
           "balance_before": bal0, "balance_after": bal1, "rows": rows}
    json.dump(doc, open(os.path.join(HERE, "results.json"), "w"), ensure_ascii=False, indent=1)
    print("calls", len(rows), "pass", sum(r["pass"] for r in rows),
          "tokens", sum(r["usage"].get("total_tokens", 0) for r in rows))

if __name__ == "__main__":
    main()
