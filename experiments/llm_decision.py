#!/usr/bin/env python3
"""pRoute LLM 决策层原型.

位置: 预测段 (布通概率 / 拥塞热点 / 置信度) 之后, 改板执行之前.
预测段只给数字, 它不知道哪几个器件是一个模块、哪个连接器贴边不能动、
这一轮该停还是该再采样一轮. 这些判断在这里由 LLM 做, 输入是预测结果
JSON, 输出是结构化决策 JSON, 全过程写决策日志 (JSONL). 去掉这一层,
预测数字没有人翻译成动作, 闭环不成立; 这一层也不许碰几何本身,
它只能选策略、定锁定、判终止, 坐标仍由采样器/布线器产生.

五件事 (一次调用全做, 理由见 notes/LLM决策层原型.md):
  1. 模块识别        从网表 + 封装 + 位置认功能模块
  2. 锁定建议        lock / soft_lock / free, 逐器件给理由
  3. 风险分级        low/medium/high/critical + 驱动因素
  4. 改板策略选择    枚举里选一, 附具体动作和被否的备选
  5. 迭代终止判断    stop / continue / escalate

本地代码只做三件不该交给 LLM 的事:
  - 输入校验: 概率越界、位号重复、热点出板等异常在调用前拦下, 不花钱.
  - 输出校验与修复: 位号必须存在于输入、枚举必须合法、已锁定器件
    不许出现在移动动作里; 不合格先带错误信息让 LLM 修一次,
    再不合格走确定性降级决策并在日志里标 degraded.
  - 决策日志: 输入哈希、prompt、原始回复、校验结果、用量, 逐行 JSONL,
    之后任何一轮决策都能复盘当时看到了什么、说了什么.

接口抽象: OpenAI 兼容 chat/completions. 两种传输:
  - env (默认): base_url + 环境变量里的 key (DEEPSEEK_API_KEY /
    OPENAI_API_KEY / LLM_API_KEY), 任何兼容服务都能接.
  - muse-deepseek: 本机 Muse 连接器代理注入凭据, key 不进进程;
    只在装了该连接器的机器上可用, 公开复现请用 env.

用法:
  python3 llm_decision.py --input prediction.json \
      --out decision.json --log decision_log.jsonl \
      --transport muse-deepseek --model deepseek-flash
  python3 llm_decision.py --self-test        # 异常输入 + mock, 不调用 LLM
  python3 llm_decision.py --input prediction.json --mock  # 离线跑通管线
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "proute.llm_decision/1"

STRATEGIES = (
    "accept_and_route",    # 布局接受, 直接送布线验证
    "local_move",          # 只动少数器件
    "relayout_module",     # 某个模块整体重排
    "rerun_ensemble",      # 回采样器再生成一轮候选
    "enlarge_board",       # 板面不够
    "increase_layers",     # 层数不够
    "manual_review",       # 预测不可信/信息不足, 交人
)
RISK_LEVELS = ("low", "medium", "high", "critical")
LOCK_ACTIONS = ("lock", "soft_lock", "free")
ITERATION_DECISIONS = ("stop", "continue", "escalate")


class InputError(ValueError):
    """输入预测 JSON 不合格. errors 是逐条问题, 一次报全."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


# ---------------------------------------------------------------- 输入校验
def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate_prediction(data) -> dict:
    """校验预测结果 JSON, 返回原对象; 不合格抛 InputError(全部问题).

    故意严格: 决策层吃进去的每个数字都会变成动作建议, 概率 1.7 这种
    输入宁可整轮拒绝, 也不能让 LLM 替上游把错误圆过去.
    """
    errors: list[str] = []
    if not isinstance(data, dict):
        raise InputError(["top level must be a JSON object"])

    board = data.get("board")
    if not isinstance(board, dict):
        errors.append("board: missing or not an object")
        board = {}
    if not board.get("id"):
        errors.append("board.id: missing")
    for k in ("width_mm", "height_mm"):
        if not _is_num(board.get(k)) or board[k] <= 0:
            errors.append(f"board.{k}: must be a positive number, got {board.get(k)!r}")
    if not isinstance(board.get("layers"), int) or board.get("layers", 0) < 1:
        errors.append(f"board.layers: must be a positive int, got {board.get('layers')!r}")

    comps = board.get("components")
    refs: list[str] = []
    if not isinstance(comps, list) or not comps:
        errors.append("board.components: must be a non-empty list")
        comps = []
    for i, c in enumerate(comps):
        if not isinstance(c, dict) or not c.get("ref"):
            errors.append(f"board.components[{i}]: missing ref")
            continue
        refs.append(str(c["ref"]))
        for k in ("x_mm", "y_mm"):
            if k in c and not _is_num(c[k]):
                errors.append(f"component {c['ref']}.{k}: not a finite number: {c[k]!r}")
    dup = sorted({r for r in refs if refs.count(r) > 1})
    if dup:
        errors.append(f"board.components: duplicate refs {dup}")
    ref_set = set(refs)

    nets = board.get("nets", [])
    if not isinstance(nets, list):
        errors.append("board.nets: must be a list")
        nets = []
    for i, n in enumerate(nets):
        if not isinstance(n, dict) or not n.get("name"):
            errors.append(f"board.nets[{i}]: missing name")

    locked = (data.get("constraints") or {}).get("locked_refs", [])
    if not isinstance(locked, list):
        errors.append("constraints.locked_refs: must be a list")
    else:
        unknown = [r for r in locked if r not in ref_set]
        if unknown:
            errors.append(f"constraints.locked_refs: unknown refs {unknown}")

    pred = data.get("prediction")
    if not isinstance(pred, dict):
        errors.append("prediction: missing or not an object")
        pred = {}
    for k in ("routability_probability", "confidence"):
        v = pred.get(k)
        if not _is_num(v) or not (0.0 <= v <= 1.0):
            errors.append(f"prediction.{k}: must be in [0,1], got {v!r}")
    hotspots = pred.get("congestion_hotspots")
    if not isinstance(hotspots, list):
        errors.append("prediction.congestion_hotspots: must be a list (may be empty)")
        hotspots = []
    w, h = board.get("width_mm"), board.get("height_mm")
    for i, hs in enumerate(hotspots):
        if not isinstance(hs, dict):
            errors.append(f"hotspot[{i}]: not an object")
            continue
        for k in ("x_mm", "y_mm", "severity"):
            if not _is_num(hs.get(k)):
                errors.append(f"hotspot[{i}].{k}: not a finite number: {hs.get(k)!r}")
        if _is_num(hs.get("severity")) and not (0.0 <= hs["severity"] <= 1.0):
            errors.append(f"hotspot[{i}].severity: must be in [0,1], got {hs['severity']!r}")
        # 热点坐标系: 板左下角原点, x 向右 y 向上. 出板即上游 bug.
        if _is_num(w) and _is_num(hs.get("x_mm")) and not (-1.0 <= hs["x_mm"] <= w + 1.0):
            errors.append(f"hotspot[{i}].x_mm={hs['x_mm']} outside board width {w}")
        if _is_num(h) and _is_num(hs.get("y_mm")) and not (-1.0 <= hs["y_mm"] <= h + 1.0):
            errors.append(f"hotspot[{i}].y_mm={hs['y_mm']} outside board height {h}")
        for r in hs.get("nearby_refs", []) or []:
            if r not in ref_set:
                errors.append(f"hotspot[{i}].nearby_refs: unknown ref {r!r}")

    # 拥塞统计自洽: 高阈值占比不可能大于低阈值占比. (变体实测里 LLM 抓到过
    # 这一矛盾; 能确定性查的就不该只靠 LLM 临场发现.)
    stats = pred.get("congestion_stats") or {}
    if isinstance(stats, dict):
        fracs = []
        for k, v in stats.items():
            if k.startswith("frac_cells_rudy_gt_") and _is_num(v):
                try:
                    fracs.append((float(k.rsplit("_", 1)[1]), v, k))
                except ValueError:
                    pass
        fracs.sort()
        for (t1, v1, k1), (t2, v2, k2) in zip(fracs, fracs[1:]):
            if v2 > v1 + 1e-9:
                errors.append(f"congestion_stats inconsistent: {k2}={v2} > {k1}={v1}")

    per_comp = pred.get("per_component_confidence", {})
    if per_comp is not None and not isinstance(per_comp, dict):
        errors.append("prediction.per_component_confidence: must be an object ref->0..1")
    elif isinstance(per_comp, dict):
        for r, v in per_comp.items():
            if r not in ref_set:
                errors.append(f"per_component_confidence: unknown ref {r!r}")
            if not _is_num(v) or not (0.0 <= v <= 1.0):
                errors.append(f"per_component_confidence[{r}]: must be in [0,1], got {v!r}")

    it = data.get("iteration", {})
    if it is not None and not isinstance(it, dict):
        errors.append("iteration: must be an object")
    elif isinstance(it, dict) and "round" in it:
        if not isinstance(it["round"], int) or it["round"] < 0:
            errors.append(f"iteration.round: must be a non-negative int, got {it['round']!r}")

    if errors:
        raise InputError(errors)
    return data


# ---------------------------------------------------------------- LLM 传输层
@dataclass
class LLMReply:
    content: str
    model: str
    usage: dict = field(default_factory=dict)
    latency_s: float = 0.0
    finish_reason: str | None = None


class OpenAICompatibleClient:
    """最小 OpenAI 兼容 chat/completions 客户端, 纯标准库.

    transport="env":           Bearer key 从环境变量读.
    transport="muse-deepseek": 本机连接器代理注入, key 不进本进程.
    """

    def __init__(self, model: str = "deepseek-flash",
                 base_url: str = "https://api.deepseek.com",
                 transport: str = "env", timeout_s: float = 180.0):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.timeout_s = timeout_s
        self.calls = 0

    def chat_json(self, system: str, user: str) -> LLMReply:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(self.base_url + "/chat/completions", data=data)
        req.add_header("Content-Type", "application/json")
        if self.transport == "muse-deepseek":
            sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
            from dynamic_credentials import add_surrogate_to_request, read_json_response
            add_surrogate_to_request(req, "custom.deepseek",
                                     allowed_hosts=["api.deepseek.com"])

            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, *args):
                    raise RuntimeError("redirect refused, verify the endpoint")

            opener = urllib.request.build_opener(NoRedirect())
            t0 = time.time()
            self.calls += 1
            with opener.open(req, timeout=self.timeout_s) as resp:
                out = read_json_response(resp)
            latency = time.time() - t0
        elif self.transport == "env":
            key = (os.environ.get("DEEPSEEK_API_KEY")
                   or os.environ.get("OPENAI_API_KEY")
                   or os.environ.get("LLM_API_KEY"))
            if not key:
                raise RuntimeError(
                    "no API key: set DEEPSEEK_API_KEY / OPENAI_API_KEY / LLM_API_KEY")
            req.add_header("Authorization", f"Bearer {key}")
            t0 = time.time()
            self.calls += 1
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                out = json.loads(resp.read().decode())
            latency = time.time() - t0
        else:
            raise ValueError(f"unknown transport {self.transport!r}")

        choice = (out.get("choices") or [{}])[0]
        return LLMReply(
            content=(choice.get("message") or {}).get("content") or "",
            model=out.get("model") or self.model,
            usage=out.get("usage") or {},
            latency_s=round(latency, 3),
            finish_reason=choice.get("finish_reason"),
        )


class MockClient:
    """离线管线测试: 回放预置回复序列 (含故意写错的, 测修复/降级路径)."""

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.model = "mock"
        self.calls = 0

    def chat_json(self, system: str, user: str) -> LLMReply:
        self.calls += 1
        content = self.replies.pop(0) if self.replies else "{}"
        return LLMReply(content=content, model="mock", usage={}, latency_s=0.0)


# ---------------------------------------------------------------- Prompt
SYSTEM_PROMPT = """你是 pRoute 的 LLM 决策层. pRoute 是预测布线系统: 预测段给出布通概率、拥塞热点、置信度, 你负责把这些数字翻译成下一轮动作. 你不产生坐标, 不改几何; 你做五件事: 模块识别、锁定建议、风险分级、改板策略选择、迭代终止判断.

硬规则:
1. 只能引用输入中存在的位号 (ref). 不确定的功能写 guess 并降 confidence, 不要编造器件型号或原理图信息.
2. constraints.locked_refs 里的器件是机械/接口锁定, 必须建议 lock, 不许出现在移动动作里.
3. 先看 prediction 的来源与置信度再下判断: 置信度低或字段标注为构造代理时, 风险不能评 low, 策略要留验证手段 (如先布线验证再定), 并在 uncertainties 里点明.
4. 策略只能从枚举选: accept_and_route, local_move, relayout_module, rerun_ensemble, enlarge_board, increase_layers, manual_review. 选 enlarge_board/increase_layers 必须有拥塞证据支撑, 不能因为概率低就默认加层.
5. 终止判断看迭代历史: 连续多轮无改善、或已达可布通验证, 就 stop; 还在改善且风险可控就 continue 并说清下一轮只改什么; 预测与实测矛盾或信息不足就 escalate.
6. 每个判断给 evidence, 引用具体数字/位号/网络名. 空话视为不合格.
7. 只输出一个 JSON 对象, 不要 markdown 代码块, 不要解释文字.

输出 JSON 结构 (字段名照抄):
{
  "modules": [{"name": str, "refs": [ref...], "function_guess": str, "evidence": [str...], "confidence": 0..1}],
  "lock_recommendations": [{"ref": ref, "action": "lock|soft_lock|free", "reason": str, "confidence": 0..1}],
  "risk": {"level": "low|medium|high|critical", "score": 0..1, "drivers": [str...],
           "hotspot_assessments": [{"hotspot_index": int, "assessment": str}]},
  "revision_strategy": {"choice": "<枚举>", "rationale": str,
    "actions": [{"type": str, "targets": [ref...], "detail": str, "expected_effect": str}],
    "alternatives_rejected": [{"choice": "<枚举>", "reason": str}]},
  "iteration": {"decision": "stop|continue|escalate", "reason": str,
                "stop_criteria_met": [str...], "next_round_focus": [str...]},
  "uncertainties": [str...]
}
lock_recommendations 覆盖关键器件即可 (枢纽/连接器/热源/锁定件), 不必逐个无源件都列."""


def build_user_prompt(prediction: dict) -> str:
    return ("以下是这一轮的预测结果 JSON. 坐标系: 板左下角原点, x 向右, y 向上, 单位 mm.\n"
            "请按系统提示输出决策 JSON.\n\n"
            + json.dumps(prediction, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 输出校验
def validate_decision(decision, prediction: dict) -> tuple[dict, list[str], list[str]]:
    """校验/修复 LLM 输出. 返回 (修复后决策, 硬错误, 修复记录).

    硬错误 = 修不了、必须让 LLM 重答或降级的问题 (结构缺失、枚举非法).
    修复 = 本地能确定性处理的问题 (未知位号剔除、锁定件被建议移动时剔除
    该动作、分数截断), 每处修复都记进日志, 不静默.
    """
    errors: list[str] = []
    repairs: list[str] = []
    if not isinstance(decision, dict):
        return {}, ["decision is not a JSON object"], repairs

    ref_set = {str(c["ref"]) for c in prediction["board"]["components"]}
    locked = set((prediction.get("constraints") or {}).get("locked_refs", []))

    def clean_refs(refs, where):
        if not isinstance(refs, list):
            errors.append(f"{where}: refs must be a list")
            return []
        kept = []
        for r in refs:
            if r in ref_set:
                kept.append(r)
            else:
                repairs.append(f"{where}: dropped unknown ref {r!r}")
        return kept

    def clamp01(v, where):
        if not _is_num(v):
            errors.append(f"{where}: must be a number in [0,1], got {v!r}")
            return 0.0
        if not (0.0 <= v <= 1.0):
            repairs.append(f"{where}: clamped {v} into [0,1]")
            return min(1.0, max(0.0, float(v)))
        return float(v)

    modules = decision.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("modules: must be a non-empty list")
        modules = []
    for i, m in enumerate(modules):
        if not isinstance(m, dict):
            errors.append(f"modules[{i}]: not an object")
            continue
        m["refs"] = clean_refs(m.get("refs"), f"modules[{i}]")
        if not m["refs"]:
            errors.append(f"modules[{i}]: no valid refs left")
        m["confidence"] = clamp01(m.get("confidence"), f"modules[{i}].confidence")

    locks = decision.get("lock_recommendations")
    if not isinstance(locks, list):
        errors.append("lock_recommendations: must be a list")
        locks = []
        decision["lock_recommendations"] = locks
    kept_locks = []
    for i, lk in enumerate(locks):
        if not isinstance(lk, dict) or lk.get("ref") not in ref_set:
            repairs.append(f"lock_recommendations[{i}]: dropped unknown ref "
                           f"{(lk or {}).get('ref')!r}")
            continue
        if lk.get("action") not in LOCK_ACTIONS:
            errors.append(f"lock_recommendations[{i}].action invalid: {lk.get('action')!r}")
            continue
        if lk["ref"] in locked and lk["action"] != "lock":
            repairs.append(f"lock_recommendations: {lk['ref']} is hard-locked in input, "
                           f"forced action {lk['action']} -> lock")
            lk["action"] = "lock"
        lk["confidence"] = clamp01(lk.get("confidence"), f"lock[{lk['ref']}].confidence")
        kept_locks.append(lk)
    decision["lock_recommendations"] = kept_locks
    # 输入锁定件必须出现在建议里, LLM 漏了就本地补 (确定性事实, 不是判断)
    covered = {lk["ref"] for lk in kept_locks}
    for r in sorted(locked - covered):
        kept_locks.append({"ref": r, "action": "lock",
                           "reason": "input constraints.locked_refs (added by validator)",
                           "confidence": 1.0})
        repairs.append(f"lock_recommendations: added missing hard-locked ref {r}")

    risk = decision.get("risk")
    if not isinstance(risk, dict):
        errors.append("risk: missing or not an object")
        risk = {}
        decision["risk"] = risk
    if risk.get("level") not in RISK_LEVELS:
        errors.append(f"risk.level invalid: {risk.get('level')!r}")
    risk["score"] = clamp01(risk.get("score"), "risk.score")

    strat = decision.get("revision_strategy")
    if not isinstance(strat, dict):
        errors.append("revision_strategy: missing or not an object")
        strat = {}
        decision["revision_strategy"] = strat
    if strat.get("choice") not in STRATEGIES:
        errors.append(f"revision_strategy.choice invalid: {strat.get('choice')!r}")
    actions = strat.get("actions")
    if not isinstance(actions, list):
        errors.append("revision_strategy.actions: must be a list")
        actions = []
        strat["actions"] = actions
    for i, a in enumerate(actions):
        if not isinstance(a, dict):
            errors.append(f"actions[{i}]: not an object")
            continue
        a["targets"] = clean_refs(a.get("targets", []), f"actions[{i}]")
        hit = [r for r in a["targets"] if r in locked]
        # 锁定件出现在动作里: 若动作是移动类, 剔除该目标; 保留其余目标.
        move_words = ("move", "relayout", "shift", "rotate", "移", "重排", "挪")
        if hit and any(w in str(a.get("type", "")).lower() or w in str(a.get("detail", ""))
                       for w in move_words):
            a["targets"] = [r for r in a["targets"] if r not in locked]
            repairs.append(f"actions[{i}]: removed hard-locked targets {hit} from move action")

    it = decision.get("iteration")
    if not isinstance(it, dict):
        errors.append("iteration: missing or not an object")
        it = {}
        decision["iteration"] = it
    if it.get("decision") not in ITERATION_DECISIONS:
        errors.append(f"iteration.decision invalid: {it.get('decision')!r}")

    # 一致性护栏: 只记录警告级修复, 不替 LLM 改判断, 但矛盾要留痕.
    pred = prediction["prediction"]
    if pred["confidence"] < 0.35 and risk.get("level") == "low":
        repairs.append("consistency: prediction confidence <0.35 but risk=low; "
                       "flagged, level left as LLM stated")
        decision.setdefault("uncertainties", []).append(
            "validator: low prediction confidence conflicts with low risk rating")
    if pred["routability_probability"] < 0.3 and strat.get("choice") == "accept_and_route":
        repairs.append("consistency: routability <0.3 but strategy=accept_and_route; flagged")
        decision.setdefault("uncertainties", []).append(
            "validator: very low routability conflicts with accept_and_route")

    return decision, errors, repairs


def fallback_decision(prediction: dict, reason: str) -> dict:
    """LLM 不可用/两次输出不合格时的确定性降级: 不装作有判断, 交人并留痕."""
    locked = (prediction.get("constraints") or {}).get("locked_refs", [])
    return {
        "modules": [],
        "lock_recommendations": [
            {"ref": r, "action": "lock", "reason": "input hard lock (fallback)",
             "confidence": 1.0} for r in locked],
        "risk": {"level": "high", "score": 0.75,
                 "drivers": [f"LLM decision unavailable: {reason}"],
                 "hotspot_assessments": []},
        "revision_strategy": {
            "choice": "manual_review",
            "rationale": "degraded fallback, no LLM judgment available",
            "actions": [], "alternatives_rejected": []},
        "iteration": {"decision": "escalate", "reason": reason,
                      "stop_criteria_met": [], "next_round_focus": []},
        "uncertainties": [f"degraded fallback: {reason}"],
        "degraded": True,
    }


# ---------------------------------------------------------------- 主流程
def decide(prediction: dict, client, log: "DecisionLog | None" = None,
           max_repairs: int = 1) -> dict:
    """一次决策: 调用 -> 解析 -> 校验 -> (带错误修一次) -> 降级兜底."""
    validate_prediction(prediction)
    user_prompt = build_user_prompt(prediction)
    if log:
        log.event("input", board_id=prediction["board"].get("id"),
                  input_sha256=hashlib.sha256(
                      json.dumps(prediction, sort_keys=True).encode()).hexdigest(),
                  routability=prediction["prediction"]["routability_probability"],
                  confidence=prediction["prediction"]["confidence"],
                  hotspots=len(prediction["prediction"]["congestion_hotspots"]))

    prompt = user_prompt
    last_problem = "no attempt made"
    for attempt in range(max_repairs + 1):
        try:
            reply = client.chat_json(SYSTEM_PROMPT, prompt)
        except Exception as e:  # 网络/鉴权/限流: 不重试同一请求, 直接降级留痕
            last_problem = f"LLM call failed: {type(e).__name__}: {e}"
            if log:
                log.event("llm_error", attempt=attempt, error=last_problem)
            break
        if log:
            log.event("llm_reply", attempt=attempt, model=reply.model,
                      usage=reply.usage, latency_s=reply.latency_s,
                      finish_reason=reply.finish_reason,
                      raw_content=reply.content)
        try:
            parsed = json.loads(reply.content)
        except json.JSONDecodeError as e:
            last_problem = f"reply is not valid JSON: {e}"
            if log:
                log.event("parse_error", attempt=attempt, error=last_problem)
            prompt = (user_prompt + "\n\n你上一条回复不是合法 JSON ("
                      + str(e) + "). 只输出一个 JSON 对象, 不要代码块.")
            continue
        decision, errors, repairs = validate_decision(parsed, prediction)
        if log:
            log.event("validation", attempt=attempt, errors=errors, repairs=repairs)
        if not errors:
            decision["schema_version"] = SCHEMA_VERSION
            decision["board_id"] = prediction["board"].get("id")
            decision["degraded"] = False
            decision["llm"] = {"model": reply.model, "attempts": attempt + 1,
                               "usage": reply.usage, "latency_s": reply.latency_s}
            if repairs:
                decision["validator_repairs"] = repairs
            if log:
                log.event("decision", degraded=False,
                          strategy=decision["revision_strategy"]["choice"],
                          risk=decision["risk"]["level"],
                          iteration=decision["iteration"]["decision"])
            return decision
        last_problem = "validation errors: " + "; ".join(errors)
        prompt = (user_prompt + "\n\n你上一条回复未通过校验:\n- "
                  + "\n- ".join(errors)
                  + "\n请修正后重新输出完整决策 JSON, 只输出 JSON 对象.")

    decision = fallback_decision(prediction, last_problem)
    decision["schema_version"] = SCHEMA_VERSION
    decision["board_id"] = prediction["board"].get("id")
    decision["llm"] = {"model": getattr(client, "model", None),
                       "attempts": getattr(client, "calls", None)}
    if log:
        log.event("decision", degraded=True, reason=last_problem)
    return decision


class DecisionLog:
    """JSONL 决策日志: 每事件一行, 含时间戳. 原始回复全文入日志, 供复盘."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, kind: str, **fields):
        row = {"ts": datetime.now(timezone.utc).isoformat(), "event": kind, **fields}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- 自测
def _mini_prediction() -> dict:
    return {
        "board": {"id": "mini", "layers": 2, "width_mm": 50.0, "height_mm": 50.0,
                  "components": [
                      {"ref": "U1", "footprint": "DIP8", "x_mm": 25, "y_mm": 25},
                      {"ref": "C1", "footprint": "0805", "x_mm": 20, "y_mm": 25},
                      {"ref": "P1", "footprint": "PinHeader1x02", "x_mm": 5, "y_mm": 25},
                      {"ref": "H1", "footprint": "hole_M3", "x_mm": 3, "y_mm": 3}],
                  "nets": [{"name": "+5V", "pins": ["U1-8", "C1-1", "P1-1"]},
                           {"name": "GND", "pins": ["U1-4", "C1-2", "P1-2"]}]},
        "constraints": {"locked_refs": ["H1", "P1"]},
        "prediction": {"routability_probability": 0.8, "confidence": 0.6,
                       "congestion_hotspots": [
                           {"x_mm": 24, "y_mm": 26, "severity": 0.5,
                            "nearby_refs": ["U1", "C1"]}]},
        "iteration": {"round": 1, "history": []},
    }


_GOOD_REPLY = json.dumps({
    "modules": [{"name": "主控+去耦", "refs": ["U1", "C1", "ZZ9"],
                 "function_guess": "DIP8 主器件与去耦电容",
                 "evidence": ["C1 与 U1 共享 +5V/GND"], "confidence": 0.8}],
    "lock_recommendations": [
        {"ref": "P1", "action": "free", "reason": "test", "confidence": 0.5}],
    "risk": {"level": "medium", "score": 0.4, "drivers": ["hotspot near U1"],
             "hotspot_assessments": [{"hotspot_index": 0, "assessment": "moderate"}]},
    "revision_strategy": {"choice": "accept_and_route", "rationale": "prob 0.8",
                          "actions": [{"type": "move", "targets": ["H1", "C1"],
                                       "detail": "move C1 closer",
                                       "expected_effect": "shorter decoupling loop"}],
                          "alternatives_rejected": []},
    "iteration": {"decision": "stop", "reason": "good enough",
                  "stop_criteria_met": ["routability>=0.8"], "next_round_focus": []},
    "uncertainties": [],
})


def self_test() -> int:
    """异常输入 + mock 输出修复/降级. 不调用真 LLM. 全过返回 0."""
    import copy
    passed = failed = 0

    def check(name, cond, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(f"  ok   {name}")
        else:
            failed += 1
            print(f"  FAIL {name} {detail}")

    print("[input validation]")
    bad_cases = []
    p = _mini_prediction(); p["prediction"]["routability_probability"] = 1.7
    bad_cases.append(("routability > 1 rejected", p))
    p = _mini_prediction(); p["prediction"]["confidence"] = float("nan")
    bad_cases.append(("NaN confidence rejected", p))
    p = _mini_prediction(); del p["prediction"]
    bad_cases.append(("missing prediction rejected", p))
    p = _mini_prediction(); p["board"]["components"] = []
    bad_cases.append(("empty components rejected", p))
    p = _mini_prediction()
    p["board"]["components"].append({"ref": "U1", "x_mm": 1, "y_mm": 1})
    bad_cases.append(("duplicate ref rejected", p))
    p = _mini_prediction()
    p["prediction"]["congestion_hotspots"][0]["x_mm"] = 999
    bad_cases.append(("hotspot outside board rejected", p))
    p = _mini_prediction(); p["constraints"]["locked_refs"] = ["NOPE"]
    bad_cases.append(("unknown locked ref rejected", p))
    p = _mini_prediction()
    p["prediction"]["congestion_hotspots"][0]["nearby_refs"] = ["GHOST"]
    bad_cases.append(("unknown nearby ref rejected", p))
    p = _mini_prediction(); p["prediction"]["per_component_confidence"] = {"U1": -0.2}
    bad_cases.append(("negative per-component confidence rejected", p))
    p = _mini_prediction()
    p["prediction"]["congestion_stats"] = {"frac_cells_rudy_gt_0.20": 0.06,
                                           "frac_cells_rudy_gt_0.35": 0.19}
    bad_cases.append(("non-monotonic congestion stats rejected", p))
    for name, payload in bad_cases:
        try:
            validate_prediction(copy.deepcopy(payload))
            check(name, False, "(no error raised)")
        except InputError:
            check(name, True)
    try:
        validate_prediction(_mini_prediction())
        check("valid mini prediction accepted", True)
    except InputError as e:
        check("valid mini prediction accepted", False, str(e))

    print("[mock decision: repair path]")
    client = MockClient([_GOOD_REPLY])
    d = decide(_mini_prediction(), client)
    check("unknown module ref ZZ9 dropped",
          d["modules"][0]["refs"] == ["U1", "C1"], str(d["modules"]))
    locks = {lk["ref"]: lk["action"] for lk in d["lock_recommendations"]}
    check("hard-locked P1 forced to lock", locks.get("P1") == "lock", str(locks))
    check("missing hard-locked H1 added", locks.get("H1") == "lock", str(locks))
    check("locked H1 removed from move action",
          d["revision_strategy"]["actions"][0]["targets"] == ["C1"],
          str(d["revision_strategy"]["actions"]))
    check("not degraded", d["degraded"] is False)

    print("[mock decision: invalid JSON then repair]")
    client = MockClient(["not json at all", _GOOD_REPLY])
    d = decide(_mini_prediction(), client)
    check("second attempt succeeds", d["degraded"] is False and client.calls == 2)

    print("[mock decision: persistent garbage -> degraded fallback]")
    client = MockClient(['{"risk": {"level": "banana"}}', '{"still": "bad"}'])
    d = decide(_mini_prediction(), client)
    check("degraded fallback escalates to manual_review",
          d["degraded"] is True
          and d["revision_strategy"]["choice"] == "manual_review"
          and d["iteration"]["decision"] == "escalate", json.dumps(d)[:200])

    print(f"self-test: {passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="pRoute LLM decision layer prototype")
    ap.add_argument("--input", help="prediction JSON path")
    ap.add_argument("--out", help="decision JSON output path (default: stdout)")
    ap.add_argument("--log", help="decision log JSONL path (append)")
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--base-url", default="https://api.deepseek.com")
    ap.add_argument("--transport", choices=("env", "muse-deepseek"), default="env")
    ap.add_argument("--mock", action="store_true", help="offline mock reply, no LLM call")
    ap.add_argument("--self-test", action="store_true",
                    help="abnormal-input + mock tests, no LLM call")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.input:
        ap.error("--input is required (or use --self-test)")

    raw = Path(args.input).read_text(encoding="utf-8")
    try:
        prediction = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"input is not valid JSON: {e}", file=sys.stderr)
        return 2
    log = DecisionLog(args.log) if args.log else None
    try:
        validate_prediction(prediction)
    except InputError as e:
        if log:
            log.event("input_rejected", errors=e.errors)
        print("input rejected (no LLM call made):", file=sys.stderr)
        for err in e.errors:
            print(f"  - {err}", file=sys.stderr)
        return 2

    client = (MockClient([_GOOD_REPLY]) if args.mock else
              OpenAICompatibleClient(model=args.model, base_url=args.base_url,
                                     transport=args.transport))
    decision = decide(prediction, client, log=log)
    text = json.dumps(decision, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"decision -> {args.out} "
              f"(strategy={decision['revision_strategy']['choice']}, "
              f"risk={decision['risk']['level']}, "
              f"iteration={decision['iteration']['decision']}, "
              f"degraded={decision['degraded']}, llm_calls={client.calls})")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
