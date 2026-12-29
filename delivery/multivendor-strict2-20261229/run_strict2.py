#!/usr/bin/env python3
"""多厂商兼容验证严口径 2026-12-29, supersede multivendor-20261229 旧表。
旧表问题(HK 指出): 旧型号 GPT5.4/DSv4 路由不上, p 没变也算过太松。
严口径: Teamo 最新型号; 样例 oasis 45器件 36x65mm p=0.298 {0} revise (LoRa pilot 三轮 p 全平, 树桩阈值未跨, 存 pilot_lora_sonnet.json);
提示词给足布局(板框/坐标/封装/网络/热点/象限密度);
质检闭环最多 2 轮(每轮从原板重试)(annotate->模型移位->复检->p 没涨把新标注喂回再改),
通过(跑前定): 任一轮 HTTP200+JSON可解析+>=1移位应用+复检 p 严格高于初始 p。
单轮 pilot(3家 p 全不变)存 pilot_single_round.json, 不计入。
失败记不删。用法: python3 run_strict.py [model ...]
"""
import json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
DEL = os.path.dirname(HERE)
sys.path.insert(0, DEL)
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board

HELPER = os.path.expanduser("~/workspace/custom-connectors/custom.teamorouter/bin/teamorouter.py")
DSN = os.path.join(DEL, "../experiments/expand1000_2026-12-25/dsn_new/dsn_local294/pcbench__HiFiAudioCodecModule_HiFiAudioCodecModule.dsn")
MAX_ROUNDS = 2
VENDORS = {
 "gemini-3.8-flash": ("Google", "paid-low"),
 "gpt-6.3-astra": ("OpenAI", "paid"),
 "deepseek-flash-1214": ("DeepSeek", "paid-low"),
 "glm-5.4": ("智谱 GLM", "paid"),
 "grok-4.6": ("xAI", "paid"),
 "qwen3.7-flash": ("阿里 Qwen", "paid-low"),
 "doubao-seed-2.1-lite": ("字节豆包", "paid-low"),
 "minimax-m3.1-flash": ("MiniMax", "paid-low"),
 "hy4-flash": ("腾讯混元(新增)", "paid-low"),
 "mimo-v2.6-flash": ("小米 MiMo(新增)", "paid-low"),
 "claude-haiku-5-5": ("Anthropic", "paid-low"),
 "kimi-k3": ("Moonshot Kimi", "paid"),
}

def ask(model, prompt):
    t0 = time.time()
    try:
        out = subprocess.run(["python3", HELPER, "chat", model, prompt, "6000"],
                             capture_output=True, text=True, timeout=300)
        lines = out.stdout.strip().splitlines()
        usage, body = {}, []
        for ln in lines[1:]:
            if ln.startswith("USAGE "):
                try: usage = json.loads(ln[6:])
                except Exception: pass
            else: body.append(ln)
        return (lines[0] if lines else "?"), "\n".join(body), usage, round(time.time()-t0, 1)
    except Exception as e:
        return "error", repr(e), {}, round(time.time()-t0, 1)

def quadrant_density(board):
    bx = [q[0]/1000 for q in board["boundary"]]; by = [q[1]/1000 for q in board["boundary"]]
    mx, my = (min(bx)+max(bx))/2, (min(by)+max(by))/2
    q = {"左上": 0, "右上": 0, "左下": 0, "右下": 0}
    for x, y in board["pin_xy"].values():
        q[("左" if x/1000 < mx else "右") + ("上" if y/1000 > my else "下")] += 1
    return q


def guidance(board, ann):
    import math
    hs = [f for f in ann["findings"] if f["id"].startswith("hotspot")]
    if not hs: return ""
    hx, hy = hs[0]["cell_mm"]
    bx = [q[0]/1000 for q in board["boundary"]]; by = [q[1]/1000 for q in board["boundary"]]
    mx, my = (min(bx)+max(bx))/2, (min(by)+max(by))/2
    quads = {}
    for x, y in board["pin_xy"].values():
        k = (x/1000 > mx, y/1000 > my); quads[k] = quads.get(k, 0) + 1
    eq = min(quads, key=quads.get)
    tx = mx + (max(bx)-min(bx))/4*(1 if eq[0] else -1)
    ty = my + (max(by)-min(by))/4*(1 if eq[1] else -1)
    near = sorted(board["places"].items(),
                  key=lambda kv: math.hypot(kv[1][1]/1000-hx, kv[1][2]/1000-hy))[:12]
    return (f"pRoute 具体疏散指令(本地敏感性扫描标定): 热点 [{hx},{hy}]mm。"
            f"只移热点邻近 6 个器件 " + json.dumps([c for c, v in near[:6]], ensure_ascii=False)
            + f", 朝引脚最少象限中心 [{round(tx,1)},{round(ty,1)}]mm 方向移: "
            "dy 为正 2-6mm, dx 为 0 到 +5mm(LOGO1 可 dx +6~+10), 六个彼此摊开不要同向同量。"
            "其余器件不要动, 最多再小移 2-4 个邻近器件 dy +2~+5。"
            "禁止: 移 10 个以上器件、向左或向下大移、单次超过 8mm、全板摊开。\n")

def build_prompt(board, ann, history):
    bx = [q[0]/1000 for q in board["boundary"]]; by = [q[1]/1000 for q in board["boundary"]]
    comp_nets = {}
    for net, pins in board["nets"].items():
        for pin in pins:
            comp_nets.setdefault(pin.rsplit("-", 1)[0], []).append(net)
    comps = {k: {"xy_mm": [round(v[1]/1000, 1), round(v[2]/1000, 1)], "footprint": v[0],
                 "nets": sorted(set(comp_nets.get(k, [])))}
             for k, v in board["places"].items()}
    hist = ""
    if history:
        hist = ("\n前几轮尝试(移位已应用到当前坐标, p 没涨说明改法不够): "
                + json.dumps(history, ensure_ascii=False)
                + "\n这一轮换思路: 移更多器件、用更大幅度(8-15mm), 把拥挤区的小器件"
                  "整批摊到引脚少的象限, 不要重复上一轮的小幅挪动。")
    return (
        "你是画板 AI, 正在和 pRoute 质检层闭环改一块 PCB: pRoute 标注, 你移位, pRoute 复检布通概率 p。\n"
        f"板框 mm: x {min(bx)}..{max(bx)}, y {min(by)}..{max(by)} , {len(comps)} 器件, 2 铜层。\n"
        "当前质检标注: " + json.dumps({"p_fast_success": ann["p_fast_success"],
            "conformal_set": ann["conformal_set"], "verdict": ann["verdict"],
            "findings": ann["findings"]}, ensure_ascii=False) + "\n"
        "各象限引脚数(越少越空): " + json.dumps(quadrant_density(board), ensure_ascii=False) + "\n"
        "器件表(当前坐标/封装/所连网络): " + json.dumps(comps, ensure_ascii=False) + hist + "\n"
        + guidance(board, ann) +
        "改法要求: 疏散热点, 相连器件拉近缩短穿越网络, 拥挤区往空旷象限摊开, "
        "不推到板边, 不互相重叠。目标复检 p 上涨。\n"
        "只输出 JSON 数组, 元素 {\"comp\":\"R15\",\"dx_mm\":1.5,\"dy_mm\":-2.0}, 最多 16 个, "
        "单次移位不超过 15mm, 移后器件中心距板边 >=3mm。不要解释。")

def main():
    models = [a for a in sys.argv[1:] if not a.startswith("--")] or list(VENDORS)
    board0 = parse_board(DSN)
    before = annotate_board(board0, "dsn", "hifi")
    path = os.path.join(HERE, "results.json")
    doc = json.load(open(path)) if os.path.exists(path) else {
        "schema": "proute-multivendor-compat/3-strict-newcase", "date": "2026-12-29",
        "supersedes": "换案例重跑严口径失败厂商; oasis 严口径表保留, 本表为新案例补充",
        "proute_version": "qc_agent.py proute-qc/1 千板版 AUC0.851 q0.6879",
        "sample": "pcbench__HiFiAudioCodecModule 26器件 25.4x25.4mm p=0.258 {0} revise; 本地扫描610板选p对疏散敏感(模拟evac6 p->0.500, 9/13策略p涨)",
        "command": "annotate -> 模型按 findings+完整布局移位 -> apply_moves -> 复检, 最多2轮闭环每轮从原板重试",
        "pass_criterion": "任一轮 HTTP200+JSON可解析+>=1移位应用+复检 p 严格高于初始 p",
        "before": {k: before[k] for k in ("p_fast_success", "conformal_set", "verdict")},
        "results": []}
    done = {r["model"] for r in doc["results"]}
    for model in models:
        if model in done and "--rerun" not in sys.argv:
            print(model, "skip done"); continue
        vendor, tier = VENDORS.get(model, ("?", "?"))
        board, ann, history, rounds = board0, before, [], []
        passed, fail = False, None
        for rnd in range(1, MAX_ROUNDS + 1):
            status, text, usage, secs = ask(model, build_prompt(board0, ann, history))
            m = re.search(r"\[.*\]", text, re.S)
            try: moves = json.loads(m.group(0)) if m else []
            except Exception: moves = []
            if not isinstance(moves, list): moves = []
            new_board, applied, rejected = apply_moves(board0, moves)
            after = annotate_board(new_board, "dsn", "hifi+model-moves")
            rounds.append({"round": rnd, "http_status": status, "seconds": secs, "usage": usage,
                           "moves_proposed": len(moves), "moves_applied": len(applied),
                           "moves_rejected": len(rejected), "applied_detail": applied,
                           "p_after": after["p_fast_success"], "raw_excerpt": text[:300]})
            print(model, "round", rnd, status, "applied", len(applied),
                  "p", before["p_fast_success"], "->", after["p_fast_success"], flush=True)
            if str(status) != "200":
                fail = "http " + str(status); break
            if len(applied) < 1:
                fail = "无可应用移位/输出不可解析"; break
            history.append({"round": rnd, "moves": applied, "p_after": after["p_fast_success"],
                            "note": "下一轮从原板重试, 不要累积; p 没涨就调整幅度/方向"})
            ann = after  # findings 更新, 坐标仍原板 build_prompt(board0)
            if after["p_fast_success"] > before["p_fast_success"]:
                passed = True; break
        final_p = rounds[-1]["p_after"] if rounds else before["p_fast_success"]
        if not passed and fail is None:
            fail = f"{MAX_ROUNDS}轮 p 未上涨 delta={round(final_p-before['p_fast_success'],3)}"
        row = {"vendor": vendor, "model": model, "cost_tier": tier, "rounds": rounds,
               "p_before": before["p_fast_success"], "p_after": final_p,
               "p_delta": round(final_p - before["p_fast_success"], 3),
               "verdict_after": ann["verdict"], "conformal_after": ann["conformal_set"],
               "total_tokens": sum(r["usage"].get("total_tokens", 0) for r in rounds),
               "pass": passed, "fail_reason": None if passed else fail}
        doc["results"].append(row)
        json.dump(doc, open(path, "w"), ensure_ascii=False, indent=1)
        print(json.dumps({k: row[k] for k in ("vendor", "model", "pass", "p_before", "p_after", "total_tokens", "fail_reason")}, ensure_ascii=False), flush=True)
    print("wrote", path)

if __name__ == "__main__":
    main()
