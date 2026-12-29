#!/usr/bin/env python3
"""DeepSeek direct-API rerun for strict multivendor case, 2026-12-29.
Same sample/prompt/pass criterion as run_strict2.py; route is HK's stored
DeepSeek API (deepseek-flash / DeepSeek-V4.1-Flash) instead of TeamoRouter.
Appends a new result row; the earlier Teamo failure row is retained.
"""
import json, os, re, sys, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from run_strict2 import DSN, build_prompt
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board
from dynamic_credentials import add_surrogate_to_request, read_json_response

MODEL = "deepseek-flash"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")

def call(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request("https://api.deepseek.com" + path, data=data)
    if data:
        req.add_header("Content-Type", "application/json")
    add_surrogate_to_request(req, "custom.deepseek", allowed_hosts=["api.deepseek.com"])
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=300) as resp:
            return resp.status, read_json_response(resp)
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8", "replace"))
        except Exception:
            body = {}
        return e.code, body

def balance_cny():
    status, out = call("/user/balance")
    infos = out.get("balance_infos") or [{}]
    return status, infos[0].get("total_balance"), out.get("is_available")

def ask(prompt):
    t0 = time.time()
    status, out = call("/chat/completions", {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 8000,
        "temperature": 0.2,
        # Default effort=high and reasoning_effort=low both spent all 8000
        # completion tokens reasoning with no JSON (attempts retained in
        # results.json). thinking=disabled is model-supported; disclose it.
        "thinking": {"type": "disabled"},
    })
    secs = round(time.time() - t0, 1)
    if status != 200:
        return status, json.dumps(out, ensure_ascii=False)[:1000], {}, secs, None
    choice = (out.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    return status, msg.get("content") or "", out.get("usage") or {}, secs, choice.get("finish_reason")

def main():
    bal_before = balance_cny()
    print("balance_before", bal_before, flush=True)
    if not bal_before[2]:
        raise SystemExit("DeepSeek balance unavailable")
    board0 = parse_board(DSN)
    before = annotate_board(board0, "dsn", "hifi")
    assert before["p_fast_success"] == 0.258, before
    ann, history, rounds = before, [], []
    passed, fail = False, None
    for rnd in range(1, 3):
        status, text, usage, secs, finish = ask(build_prompt(board0, ann, history))
        m = re.search(r"\[.*\]", text, re.S)
        try:
            moves = json.loads(m.group(0)) if m else []
        except Exception:
            moves = []
        if not isinstance(moves, list):
            moves = []
        new_board, applied, rejected = apply_moves(board0, moves)
        after = annotate_board(new_board, "dsn", "hifi+model-moves")
        rounds.append({"round": rnd, "http_status": str(status), "seconds": secs,
                       "usage": usage, "finish_reason": finish,
                       "moves_proposed": len(moves), "moves_applied": len(applied),
                       "moves_rejected": len(rejected), "applied_detail": applied,
                       "p_after": after["p_fast_success"], "raw_excerpt": text[:1000]})
        print(MODEL, "round", rnd, status, "finish", finish, "applied", len(applied),
              "p", before["p_fast_success"], "->", after["p_fast_success"],
              "usage", usage, flush=True)
        if status != 200:
            fail = "http " + str(status); break
        if len(applied) < 1:
            fail = "无可应用移位/输出不可解析"; break
        history.append({"round": rnd, "moves": applied, "p_after": after["p_fast_success"],
                        "note": "下一轮从原板重试, 不要累积; p 没涨就调整幅度/方向"})
        ann = after
        if after["p_fast_success"] > before["p_fast_success"]:
            passed = True; break
    final_p = rounds[-1]["p_after"] if rounds else before["p_fast_success"]
    if not passed and fail is None:
        fail = f"2轮 p 未上涨 delta={round(final_p-before['p_fast_success'],3)}"
    bal_after = balance_cny()
    row = {"vendor": "DeepSeek", "model": MODEL,
           "model_name": "DeepSeek-V4.1-Flash (badge 1214)",
           "route": "DeepSeek direct API (HK stored key), rerun after top-up 2026-12-29, thinking=disabled",
           "cost_tier": "paid-low", "rounds": rounds,
           "p_before": before["p_fast_success"], "p_after": final_p,
           "p_delta": round(final_p - before["p_fast_success"], 3),
           "verdict_after": ann["verdict"], "conformal_after": ann["conformal_set"],
           "total_tokens": sum(r["usage"].get("total_tokens", 0) for r in rounds),
           "balance_cny_before": bal_before[1], "balance_cny_after": bal_after[1],
           "pass": passed, "fail_reason": None if passed else fail}
    path = os.path.join(HERE, "results.json")
    doc = json.load(open(path))
    doc["results"].append(row)
    doc["deepseek_direct_rerun"] = "2026-12-29 HK topped up; direct deepseek-flash rerun appended, earlier Teamo deepseek-flash-1214 failure retained"
    json.dump(doc, open(path, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: row[k] for k in ("vendor", "model", "pass", "p_before", "p_after",
          "total_tokens", "balance_cny_before", "balance_cny_after", "fail_reason")},
          ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
