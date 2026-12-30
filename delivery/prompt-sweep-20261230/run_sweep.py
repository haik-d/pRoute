#!/usr/bin/env python3
"""提示词多版横向矩阵 2026-12-30: 6版 x 多模型 x 多板。
HK: 多测, 记录从多少版里选出现在这一版。提示词基线=插件当前版
(预览校准窄范围 B 结构, ai-snapshot.js 快照 sha 见汇总)。
通过口径: HTTP200 + JSON可解析 + >=1移位应用 + 复检 p 严格上涨。失败记不删。
凭证走连接器 dynamic_credentials, 不落盘。"""
import json, os, re, subprocess, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); DEL = os.path.dirname(HERE); ROOT = os.path.dirname(DEL)
sys.path.insert(0, DEL); sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board

BOARDS = {
 "hifi": os.path.join(ROOT, "experiments/expand1000_2026-12-25/dsn_new/dsn_local294/pcbench__HiFiAudioCodecModule_HiFiAudioCodecModule.dsn"),
 "oasis": os.path.join(ROOT, "experiments/expand1000_2026-12-25/dsn_new/dsn_local294/corpus__justbuchanan__oasis__pcb.dsn"),
 "sample": os.path.join(DEL, "examples/sample.dsn"),
}

def plugin_board(b):
    pin_net = {}
    for net, pins in b["nets"].items():
        for p in pins: pin_net[p] = net
    comps = [{"id": k, "designator": k, "x": v[1], "y": v[2]} for k, v in b["places"].items()]
    pins = []
    for pid, (x, y) in b["pin_xy"].items():
        comp = pid.rsplit("-", 1)[0].split("@")[0]
        pins.append({"comp": comp, "x": x, "y": y, "net": pin_net.get(pid, "")})
    return {"components": comps, "pins": pins, "boundary": b["boundary"],
            "layers": len(b["layers"]) or 2}

def node_call(fn, inp):
    js = f"""
const ai=require({json.dumps(os.path.join(HERE,'ai-snapshot.js'))});
const pr=require({json.dumps(os.path.join(ROOT,'plugin/src/predict.js'))});
const model=require({json.dumps(os.path.join(DEL,'data/gbm_struct_model.json'))});
let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{{const o=JSON.parse(d); {fn} }});"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(inp),
                         capture_output=True, text=True, timeout=120)
    if out.returncode: raise RuntimeError(out.stderr[:500])
    return json.loads(out.stdout)

def board_prompt(board_name):
    b = parse_board(BOARDS[board_name]); ann = annotate_board(b, "dsn", board_name)
    pb = plugin_board(b)
    r = node_call("""const plan=ai.buildEvacuationPlan(o.board,o.ann,pr.predict,model);
console.log(JSON.stringify({prompt:ai.buildAiPrompt(o.board,o.ann,plan),plan}));""",
        {"board": pb, "ann": {"p_fast_success": ann["p_fast_success"],
         "conformal_set": ann["conformal_set"], "verdict": ann["verdict"],
         "findings": ann["findings"]}})
    return b, ann, pb, r["prompt"], r["plan"]

def generic(prompt):
    keep = []
    for para in prompt.split("\n"):
        if para.startswith("pRoute 具体疏散指令") or para.startswith("- ") \
           or para.startswith("其余器件不要动"):
            continue
        keep.append(para)
    return "\n".join(keep) + "\n只移热点附近器件, 朝空旷处摊开, 最多8个, 单轴不超过10mm。"

VARIANTS = {
 "V1-plugin-current": lambda p: p,
 "V2-center-small": lambda p: p + "\n保守版: 每个移位取给定范围的中心值附近, 不要贴范围边缘, 宁可少移1-2个也不要凑满。",
 "V3-few3": lambda p: p + "\n只移离热点最近的3个候选器件, 其余候选也不动, 幅度取范围中心。",
 "V4-range-edge": lambda p: p + "\n幅度版: 候选全移, 每个移位取给定范围里离热点最远的边缘值, 彼此错开。",
 "V5-checklist": lambda p: p + ("\n输出前逐项自检(不要写出来): 1)只移点名候选; 2)dx/dy都在范围内;"
    " 3)向量两两不同至少差1mm; 4)移后离热点更远且不与器件中心距<3mm; 不合格的删掉。"),
 "V6-generic": generic,
}

def ask(url, connector, host, payload):
    t0 = time.time()
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, connector, allowed_hosts=[host])
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a): raise RuntimeError("redirect refused")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=300) as r:
            out = read_json_response(r); st = r.status
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:400], {}, round(time.time()-t0, 1)
    except Exception as e:
        return "error", repr(e)[:400], {}, round(time.time()-t0, 1)
    try: text = out["choices"][0]["message"].get("content") or ""
    except Exception: text = json.dumps(out)[:400]
    return st, text, out.get("usage", {}), round(time.time()-t0, 1)

SYS = {"role": "system", "content": "你只输出 JSON 数组, 不解释。"}
def ask_model(provider, model, prompt):
    msgs = [SYS, {"role": "user", "content": prompt}]
    if provider == "grok":
        return ask("https://api.x.ai/v1/chat/completions", "custom.grok", "api.x.ai",
                   {"model": model, "messages": msgs, "max_tokens": 8000,
                    "reasoning_effort": "low", "temperature": 0.2})
    if provider == "deepseek":
        return ask("https://api.deepseek.com/chat/completions", "custom.deepseek",
                   "api.deepseek.com",
                   {"model": model, "messages": msgs, "max_tokens": 2000,
                    "temperature": 0.2, "thinking": {"type": "disabled"}})
    return ask("https://api.teamorouter.com/v1/chat/completions", "custom.teamorouter",
               "api.teamorouter.com",
               {"model": model, "messages": msgs, "max_tokens": 6000, "temperature": 0.2})

LOCK = threading.Lock()
def run_one(job, ctx):
    provider, model, board_name, variant = job
    b, ann, pb, base_prompt, plan = ctx[board_name]
    prompt = VARIANTS[variant](base_prompt)
    st, text, usage, secs = ask_model(provider, model, prompt)
    m = re.search(r"\[.*\]", text, re.S)
    try: moves = json.loads(m.group(0)) if m else []
    except Exception: moves = []
    if not isinstance(moves, list): moves = []
    val = node_call("console.log(JSON.stringify(ai.validateAiMoves(o.board,o.moves,o.plan)));",
                    {"board": pb, "plan": plan, "moves": moves})
    pmoves = [{"comp": a["designator"], "dx_mm": a["dx_mm"], "dy_mm": a["dy_mm"]}
              for a in val["applied"]]
    nb, applied, _ = apply_moves(b, pmoves)
    after = annotate_board(nb, "dsn", board_name + "+moves")
    row = {"provider": provider, "model": model, "board": board_name, "variant": variant,
           "http": st, "seconds": secs, "usage_total": usage.get("total_tokens"),
           "moves_proposed": len(moves), "moves_applied": len(applied),
           "p_before": ann["p_fast_success"], "p_after": after["p_fast_success"],
           "p_delta": round(after["p_fast_success"] - ann["p_fast_success"], 3),
           "pass": bool(str(st) == "200" and len(applied) >= 1
                        and after["p_fast_success"] > ann["p_fast_success"]),
           "raw_excerpt": text[:300]}
    with LOCK:
        print(provider, model, board_name, variant, st, "applied", len(applied),
              "p", row["p_before"], "->", row["p_after"],
              "PASS" if row["pass"] else "fail", secs, "s", flush=True)
        path = os.path.join(HERE, "results.json")
        doc = json.load(open(path)) if os.path.exists(path) else {"date": "2026-12-30", "rows": []}
        doc["rows"].append(row); json.dump(doc, open(path, "w"), ensure_ascii=False, indent=1)
    return row

if __name__ == "__main__":
    ctx = {name: board_prompt(name) for name in BOARDS}
    for name, (b, ann, pb, prompt, plan) in ctx.items():
        print(name, "p", ann["p_fast_success"], "candidates",
              [c["designator"] for c in plan["candidates"]],
              "preview", plan.get("preview"), "search", plan.get("preview_search"), flush=True)
    jobs = []
    main_models = [("grok", "grok-4.6"), ("deepseek", "deepseek-flash"),
                   ("teamo", "claude-haiku-5-5"), ("teamo", "qwen4-max")]
    for provider, model in main_models:
        for board in ["hifi", "oasis"]:
            for variant in VARIANTS:
                jobs.append((provider, model, board, variant))
    for provider, model in [("teamo", "glm-5.4"), ("teamo", "gemini-3.8-flash"),
                            ("teamo", "kimi-k3")]:
        for board in ["hifi", "oasis", "sample"]:
            jobs.append((provider, model, board, "V1-plugin-current"))
    for provider, model in main_models:
        jobs.append((provider, model, "sample", "V1-plugin-current"))
    print("jobs", len(jobs), flush=True)
    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(lambda j: run_one(j, ctx), jobs))
    print("done")
