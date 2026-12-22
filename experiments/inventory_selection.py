#!/usr/bin/env python3
"""库存感知选型：嘉立创 SMT 基础库优先、扩展库换料费避开。

每个 BOM 位置给 >=3 个参数/封装匹配的真实候选并打分说明理由。
数据源（均为公开接口，无需密钥，不下单、不花钱）：
  1. jlcsearch 社区接口 https://jlcsearch.tscircuit.com/api/search
     给 is_basic / is_preferred 标志（口径为 JLCPCB 国际站基础库）、
     参考价，库存字段经常缺失。
  2. 立创商城直连 https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=Cxxxxx
     给型号、品牌、封装、库存、阶梯价，用于交叉验证候选真实性。

查不到的字段一律标 unknown，不编库存、不编库类型。国内嘉立创基础库
名单与国际站可能不完全一致，最终以下单页显示为准；本模块的打分只
保证「按公开标志」基础库优先。

换料费口径（嘉立创官网 SMT 说明，2026-12-22 查）：
  经济型：基础库免换料费，扩展库 20 元/种；
  标准型：基础库与扩展库均 8 元/种。
  换料费按「种」（唯一料号）收，与用量无关；同一料号用在多个位置只收一次。

用法：
  python3 experiments/inventory_selection.py            # 联网实测，写结果 JSON 并打印
  python3 experiments/inventory_selection.py --offline  # 用已有快照重打分，不联网
  python3 experiments/inventory_selection.py --self-test
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

JLCSEARCH = "https://jlcsearch.tscircuit.com/api/search"
LCSC_DETAIL = "https://wmsc.lcsc.com/ftps/wm/product/detail"
RESULT_PATH = Path(__file__).with_name("inventory_selection_result.json")
UA = "pRoute-inventory-selection/0.1 (research prototype)"
EXTENDED_FEE_CNY = 20.0   # 经济型扩展库换料费，元/种
STANDARD_FEE_CNY = 8.0    # 标准型每种换料费，元/种
REQUEST_GAP_S = 0.5       # 对公开接口友好一点


# ---------------------------------------------------------------- 位置定义
@dataclass
class Position:
    ref: str                 # 位号组，如 R1
    spec: str                # 参数规格说明
    qty_per_board: int
    packages: list[str]      # 允许的封装（精确匹配）
    must: list[str]          # 描述里必须出现的参数词（任一命中，见 must_all）
    must_all: bool = True
    exclude: list[str] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)   # jlcsearch 发现查询
    seeds: list[str] = field(default_factory=list)     # 已知常用料号 C 编号，仍逐个验证


# 一块 20-60 器件 2 层板的代表性 BOM（11 个位置组）。
# seeds 是业界常用料号，写在这里不等于可信：运行时逐个走两个接口验证，
# 验证不过的丢弃并在结果里留痕。
POSITIONS: list[Position] = [
    Position("R1", "10kΩ 0603 ±1% 上拉/分压", 4, ["0603"], ["10kΩ", "±1%"],
             exclude=["Networks", "Arrays", "0603x"],
             queries=["10k 0603 resistor 1%"],
             seeds=["C25804", "C98220", "C169849"]),
    Position("R2", "1kΩ 0603 ±1% 限流", 2, ["0603"], ["1kΩ", "±1%"],
             exclude=["Networks", "Arrays", "0603x"],
             queries=["1k 0603 resistor 1%"],
             seeds=["C21190"]),
    Position("C1", "100nF 0603 X7R 去耦", 6, ["0603"], ["100nF", "X7R"],
             queries=["100nF 0603 X7R"],
             seeds=["C14663", "C913912"]),
    Position("C2", "10uF 0805 X5R/X7R 电源储能", 2, ["0805"], ["10uF"],
             queries=["10uF 0805 X5R capacitor", "10uF 0805 MLCC", "CL21A106"],
             seeds=["C15850"]),
    Position("C3", "1uF 0603 X5R/X7R", 2, ["0603"], ["1uF"],
             exclude=["Y5V", "Z5U"],
             queries=["1uF 0603 X7R capacitor"],
             seeds=["C106214"]),
    Position("D1", "红色 LED 0603 指示", 1, ["0603"], ["LED", "Red"],
             exclude=["Emerald", "Green", "Blue", "White", "Yellow"],
             queries=["red LED 0603"],
             seeds=[]),
    Position("D2", "SS14 肖特基 SMA 防反接", 1, ["SMA"], ["SS14"],
             queries=["SS14 SMA schottky"],
             seeds=["C2480"]),
    Position("Q1", "2N7002 SOT-23 N 沟道 MOS", 2, ["SOT-23"], ["2N7002"],
             queries=["2N7002 SOT-23"],
             seeds=["C8545"]),
    Position("U1", "AMS1117-3.3 SOT-223 LDO", 1, ["SOT-223"], ["AMS1117-3.3"],
             queries=["AMS1117-3.3 SOT-223"],
             seeds=["C6186"]),
    Position("U2", "STM32F103C8T6 LQFP-48 主控（等价候选含 C6/CB/GD32，"
             "flash 与兼容性需人工核）", 1, ["LQFP-48"],
             ["STM32F103C8", "STM32F103C6", "STM32F103CB", "GD32F103C8"],
             must_all=False,
             queries=["STM32F103C8T6", "STM32F103C6T6", "GD32F103C8T6"],
             seeds=["C8734"]),
    Position("J1", "USB Type-C 16P 贴片母座", 1, ["SMD", "USB-C-SMD", "Type-C"],
             ["Type-C", "USB"],
             queries=["USB Type-C 16P SMD connector"],
             seeds=[]),
]


# ---------------------------------------------------------------- 数据获取
def http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def jlcsearch(q: str, limit: int = 30) -> list[dict]:
    url = JLCSEARCH + "?" + urllib.parse.urlencode(
        {"q": q, "limit": limit, "full": "true"})
    data = http_json(url)
    return data.get("components", []) or []


def lcsc_detail(code: str) -> dict | None:
    """立创直连验证：型号/品牌/封装/库存/阶梯价。查不到返回 None。"""
    url = LCSC_DETAIL + "?" + urllib.parse.urlencode({"productCode": code})
    try:
        data = http_json(url)
    except Exception:
        return None
    if data.get("code") != 200 or not data.get("result"):
        return None
    r = data["result"]
    prices = r.get("productPriceList") or []
    return {
        "mpn": r.get("productModel"),
        "brand": r.get("brandNameEn"),
        "package": r.get("encapStandard"),
        "stock": r.get("stockNumber"),
        "price_usd_first_ladder": prices[0].get("usdPrice") if prices else None,
        "intro": r.get("productIntroEn"),
    }


# ---------------------------------------------------------------- 候选与打分
@dataclass
class Candidate:
    lcsc: str
    mpn: str | None
    package: str | None
    description: str
    is_basic: bool | None      # None = 接口没给，不猜
    is_preferred: bool | None
    stock: int | None          # 立创直连库存优先；None = 查不到
    stock_jlcsearch: int | None
    price_usd: float | None
    source: str                # seed / discovery / seed+discovery
    verified: bool             # 立创直连查到该 C 编号
    brand: str | None = None
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)

    @property
    def library(self) -> str:
        if self.is_basic:
            return "basic"
        if self.is_preferred:
            return "preferred"
        if self.is_basic is False:
            return "extended"
        return "unknown"

    @property
    def fee_cny(self) -> float:
        """经济型口径下该料号单独占一种的换料费。preferred 国际站经济型
        免换料费，国内口径未知，单独在汇总里报区间。"""
        return 0.0 if self.library in ("basic", "preferred") else EXTENDED_FEE_CNY


def _pkg_ok(pkg: str, allowed: list[str]) -> bool:
    """封装别名归一：SMA(DO-214AC)/SMA_DO-214AC -> SMA，SOT-223-3 -> SOT-223，
    LQFP-48(7x7) -> LQFP-48；但 SMAF/SMAG/SOT-523 不得冒充 SMA/SOT-23。"""
    norm = re.sub(r"\(.*\)", "", pkg).replace("_", "-").strip()
    return any(norm == a or norm.startswith(a + "-") for a in allowed)


def _token_hit(token: str, text: str) -> bool:
    """数值词边界：2.1kΩ/22.1kΩ 不得命中 1kΩ，21uF 不得命中 1uF。"""
    return re.search(r"(?<![0-9.])" + re.escape(token), text, re.I) is not None


def param_match(pos: Position, cand: Candidate) -> tuple[bool, str]:
    desc = cand.description or ""
    pkg = (cand.package or "").strip()
    if pos.ref == "J1":
        # 连接器封装命名不统一：描述含 Type-C 且非直插即算封装可接受，
        # 但打分理由里明说封装需人工对 footprint。
        if "Type-C" not in desc and "USB" not in desc:
            return False, "描述无 Type-C/USB"
        if any(x in desc for x in ("Through Hole", "插件")):
            return False, "直插件，不是贴片"
    else:
        if not _pkg_ok(pkg, pos.packages):
            return False, f"封装 {pkg or 'unknown'} 不在 {pos.packages}"
    hay = desc + " " + (cand.mpn or "")
    hits = [m for m in pos.must if _token_hit(m, hay)]
    if pos.must_all and len(hits) < len(pos.must):
        return False, f"参数词缺失 {set(pos.must) - set(hits)}"
    if not pos.must_all and not hits:
        return False, "参数词无一命中"
    bad = [x for x in pos.exclude if x.lower() in desc.lower()]
    if bad:
        return False, f"命中排除词 {bad}"
    return True, "参数+封装匹配"


def score_candidate(pos: Position, cand: Candidate, pool_prices: list[float],
                    boards: int = 5) -> None:
    """0-100 分：库类型 40 + 库存覆盖 25 + 参数匹配 20 + 价格 15。"""
    reasons: list[str] = []
    # 库类型：换料费是小批量下单的大头，权重最高
    lib_pts = {"basic": 40, "preferred": 32, "extended": 8, "unknown": 0}[cand.library]
    reasons.append({
        "basic": "基础库 +40：经济型免换料费，飞达常驻",
        "preferred": "优选扩展库 +32：国际站经济型免换料费，国内口径待下单页确认",
        "extended": "扩展库 +8：经济型每种 ¥20 换料费，能避则避",
        "unknown": "库类型 unknown +0：接口未给标志，不猜",
    }[cand.library])
    # 库存覆盖：按 boards 块板的需求量算覆盖倍数，对数压缩
    need = max(1, pos.qty_per_board * boards)
    if cand.stock is None:
        stock_pts = 0
        reasons.append("库存 unknown +0：立创直连未返回库存数")
    elif cand.stock <= 0:
        stock_pts = 0
        reasons.append("库存 0 +0：无货")
    else:
        cover = cand.stock / need
        stock_pts = round(25 * min(1.0, math.log10(cover + 1) / 4), 1)
        reasons.append(f"库存 {cand.stock} +{stock_pts}：覆盖 {boards} 块板需求"
                       f"（{need} 颗）约 {cover:,.0f} 倍")
    # 参数匹配：进池已过硬过滤，这里按描述完整度给分
    ok, why = param_match(pos, cand)
    param_pts = 20 if ok else 0
    reasons.append(f"参数封装 {'+20' if ok else '+0'}：{why}（{pos.spec}）")
    if pos.ref == "J1":
        param_pts = 12
        reasons[-1] = "参数封装 +12：连接器封装命名不统一，footprint 需人工核对"
    # 价格：池内相对位置，越便宜越高；无价给 0 并明说
    if cand.price_usd is None or not pool_prices:
        price_pts = 0
        reasons.append("价格 unknown +0：接口未返回单价")
    else:
        lo, hi = min(pool_prices), max(pool_prices)
        frac = 1.0 if hi == lo else 1 - (cand.price_usd - lo) / (hi - lo)
        price_pts = round(15 * frac, 1)
        reasons.append(f"单价 ${cand.price_usd:g} +{price_pts}：池内"
                       f" ${lo:g}–${hi:g} 相对位置")
    cand.score = round(lib_pts + stock_pts + param_pts + price_pts, 1)
    cand.reasons = reasons


def collect_position(pos: Position, log: list[str]) -> list[Candidate]:
    """种子 + 发现查询合并去重，逐个立创直连验证，硬过滤后打分排序。"""
    raw: dict[str, dict] = {}
    sources: dict[str, set[str]] = {}
    for code in pos.seeds:
        time.sleep(REQUEST_GAP_S)
        try:
            hits = jlcsearch(code, limit=5)
        except Exception as exc:
            log.append(f"{pos.ref} seed {code} jlcsearch 失败: {exc!r}")
            hits = []
        exact = [h for h in hits if f"C{h.get('lcsc')}" == code]
        if exact:
            raw[code] = exact[0]
            sources.setdefault(code, set()).add("seed")
        else:
            log.append(f"{pos.ref} seed {code} jlcsearch 无精确命中，仍走立创直连验证")
            raw.setdefault(code, {"lcsc": int(code[1:])})
            sources.setdefault(code, set()).add("seed")
    for q in pos.queries:
        time.sleep(REQUEST_GAP_S)
        try:
            hits = jlcsearch(q, limit=30)
        except Exception as exc:
            log.append(f"{pos.ref} query {q!r} 失败: {exc!r}")
            continue
        for h in hits:
            code = f"C{h.get('lcsc')}"
            if code not in raw:
                raw[code] = h
                sources.setdefault(code, set()).add("discovery")
            else:
                sources[code].add("discovery")

    # 预筛：先硬过滤，再按库类型/库存/价格粗排，只对前 12 个做直连验证，
    # 避免给几十个明显陪跑的料号逐个发请求。
    probes: list[Candidate] = []
    for code, h in raw.items():
        desc = h.get("description") or ""
        pkg = h.get("package")
        # 先用 jlcsearch 描述做硬过滤，省得给明显不匹配的料号查直连
        probe = Candidate(code, h.get("mfr"), pkg, desc, h.get("is_basic"),
                          h.get("is_preferred"), None, h.get("stock"),
                          h.get("price"), "+".join(sorted(sources[code])), False)
        ok, why = param_match(pos, probe)
        if not ok:
            log.append(f"{pos.ref} {code} {h.get('mfr')} 过滤掉：{why}")
            continue
        probes.append(probe)
    probes.sort(key=lambda c: (c.fee_cny, -(c.stock_jlcsearch or 0),
                               c.price_usd if c.price_usd is not None else 9e9))
    if len(probes) > 12:
        log.append(f"{pos.ref} 硬过滤后 {len(probes)} 个，只验证粗排前 12 个")
        probes = probes[:12]
    cands: list[Candidate] = []
    for probe in probes:
        code = probe.lcsc
        time.sleep(REQUEST_GAP_S)
        detail = lcsc_detail(code)
        if detail is None:
            log.append(f"{pos.ref} {code} 立创直连查不到，标 unverified")
            probe.verified = False
            cands.append(probe)
            continue
        probe.verified = True
        probe.brand = detail["brand"]
        probe.stock = detail["stock"]
        if detail["mpn"]:
            probe.mpn = detail["mpn"]
        if detail["package"]:
            probe.package = detail["package"]
        if probe.price_usd is None:
            probe.price_usd = detail["price_usd_first_ladder"]
        # 直连封装与需求冲突时以直连为准再过滤一次
        ok, why = param_match(pos, probe)
        if not ok:
            log.append(f"{pos.ref} {code} {probe.mpn} 直连封装复核过滤掉：{why}")
            continue
        cands.append(probe)

    prices = [c.price_usd for c in cands if c.price_usd is not None]
    for c in cands:
        score_candidate(pos, c, prices)
    # 同分时基础库、库存高者靠前；无货沉底
    cands.sort(key=lambda c: (-c.score, c.fee_cny, -(c.stock or 0)))
    return cands


# ---------------------------------------------------------------- 汇总
def fee_summary(picks: dict[str, Candidate]) -> dict:
    """按唯一料号去重算换料费。同一料号多位置只收一次。"""
    uniq = {c.lcsc: c for c in picks.values()}
    basic = [c for c in uniq.values() if c.library == "basic"]
    pref = [c for c in uniq.values() if c.library == "preferred"]
    ext = [c for c in uniq.values() if c.library in ("extended", "unknown")]
    return {
        "unique_types": len(uniq),
        "basic_types": len(basic),
        "preferred_types": len(pref),
        "extended_or_unknown_types": len(ext),
        # 经济型：basic 免；preferred 按国际站口径免、按国内未知口径收 ¥20，给区间
        "economic_fee_cny_low": len(ext) * EXTENDED_FEE_CNY,
        "economic_fee_cny_high": (len(ext) + len(pref)) * EXTENDED_FEE_CNY,
        "standard_fee_cny": len(uniq) * STANDARD_FEE_CNY,
        "extended_codes": sorted(c.lcsc for c in ext),
        "preferred_codes": sorted(c.lcsc for c in pref),
    }


def run_live(boards: int = 5) -> dict:
    log: list[str] = []
    positions_out = []
    picks: dict[str, Candidate] = {}
    naive_picks: dict[str, Candidate] = {}
    for pos in POSITIONS:
        cands = collect_position(pos, log)
        shown = cands[:5]
        if cands:
            picks[pos.ref] = cands[0]
            priced = [c for c in cands if c.price_usd is not None]
            if priced:
                naive_picks[pos.ref] = min(priced, key=lambda c: c.price_usd)
        positions_out.append({
            "ref": pos.ref, "spec": pos.spec, "qty_per_board": pos.qty_per_board,
            "candidate_pool": len(cands),
            "candidates_shown": [cand_dict(c) for c in shown],
            "pick": cands[0].lcsc if cands else None,
            "naive_cheapest_pick": naive_picks[pos.ref].lcsc if pos.ref in naive_picks else None,
        })
        print(f"{pos.ref} {pos.spec}: 池 {len(cands)} 个，"
              f"选 {picks[pos.ref].lcsc if pos.ref in picks else '无'}")
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "boards_assumed": boards,
        "sources": {
            "library_flags": "jlcsearch.tscircuit.com /api/search (is_basic/is_preferred, JLCPCB 国际站口径)",
            "stock_price_verify": "wmsc.lcsc.com 立创直连 product/detail",
            "fee_rule": "嘉立创官网 SMT 说明：经济型基础库免、扩展库 ¥20/种；标准型 ¥8/种",
        },
        "positions": positions_out,
        "fee_aware": fee_summary(picks),
        "fee_naive_cheapest": fee_summary(naive_picks),
        "log": log,
    }
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    return result


def cand_dict(c: Candidate) -> dict:
    return {
        "lcsc": c.lcsc, "mpn": c.mpn, "brand": c.brand, "package": c.package,
        "library": c.library, "is_basic": c.is_basic,
        "is_preferred": c.is_preferred, "stock_lcsc": c.stock,
        "stock_jlcsearch": c.stock_jlcsearch, "price_usd": c.price_usd,
        "source": c.source, "verified_lcsc": c.verified,
        "description": c.description, "score": c.score, "reasons": c.reasons,
        "fee_cny_if_unique": c.fee_cny,
    }


def print_report(result: dict) -> None:
    for p in result["positions"]:
        print(f"\n{p['ref']} {p['spec']} ×{p['qty_per_board']}/板"
              f"（池 {p['candidate_pool']}，展示 {len(p['candidates_shown'])}）")
        for i, c in enumerate(p["candidates_shown"], 1):
            stock = c["stock_lcsc"] if c["stock_lcsc"] is not None else "unknown"
            price = f"${c['price_usd']:g}" if c["price_usd"] is not None else "unknown"
            print(f"  {i}. {c['lcsc']} {c['mpn']} [{c['package']}] {c['library']}"
                  f" 库存 {stock} 单价 {price} 分 {c['score']}"
                  f"{' ←选' if c['lcsc'] == p['pick'] else ''}")
            for r in c["reasons"]:
                print(f"     - {r}")
    fa, fn = result["fee_aware"], result["fee_naive_cheapest"]
    print(f"\n库存感知选型：{fa['unique_types']} 种，基础库 {fa['basic_types']}，"
          f"优选 {fa['preferred_types']}，扩展/未知 {fa['extended_or_unknown_types']}")
    print(f"  经济型换料费 ¥{fa['economic_fee_cny_low']:g}–{fa['economic_fee_cny_high']:g}"
          f"（扩展 {fa['extended_codes']}），标准型 ¥{fa['standard_fee_cny']:g}")
    print(f"只看单价选型：经济型换料费 ¥{fn['economic_fee_cny_low']:g}–"
          f"{fn['economic_fee_cny_high']:g}（扩展 {fn['extended_codes']}），"
          f"标准型 ¥{fn['standard_fee_cny']:g}")


# ---------------------------------------------------------------- 自测
def self_test() -> int:
    pos = Position("RX", "10kΩ 0603", 4, ["0603"], ["10kΩ"])
    basic = Candidate("C1", "BASIC10K", "0603", "10kΩ 0603 Resistor",
                      True, False, 500_000, None, 0.01, "seed", True)
    ext_cheap = Candidate("C2", "EXT10K", "0603", "10kΩ 0603 Resistor",
                          False, False, 500_000, None, 0.001, "discovery", True)
    unknown = Candidate("C3", "UNK10K", "0603", "10kΩ 0603 Resistor",
                        None, None, None, None, None, "discovery", False)
    prices = [0.01, 0.001]
    for c in (basic, ext_cheap, unknown):
        score_candidate(pos, c, prices)
    assert basic.score > ext_cheap.score, "基础库必须压过便宜扩展库"
    assert ext_cheap.fee_cny == 20.0 and basic.fee_cny == 0.0
    assert unknown.library == "unknown" and unknown.stock is None
    assert any("unknown" in r for r in unknown.reasons), "查不到必须明说 unknown"
    # 参数/封装硬过滤
    wrong_pkg = Candidate("C4", "X", "0805", "10kΩ 0805 Resistor",
                          True, False, 1, None, 0.01, "seed", True)
    assert not param_match(pos, wrong_pkg)[0]
    wrong_val = Candidate("C5", "Y", "0603", "5.1Ω 0603 Resistor",
                          True, False, 1, None, 0.01, "seed", True)
    assert not param_match(pos, wrong_val)[0], "5.1Ω 不能混进 10k 池"
    # 数值词边界与封装别名（2026-12-22 实测踩坑回归）
    assert not _token_hit("1kΩ", "2.1kΩ 0603") and _token_hit("1kΩ", "100mW 1kΩ 75V")
    assert not _token_hit("1uF", "21uF") and _token_hit("10uF", "10uF 25V X5R")
    assert _pkg_ok("SMA(DO-214AC)", ["SMA"]) and _pkg_ok("SOT-223-3", ["SOT-223"])
    assert _pkg_ok("LQFP-48(7x7)", ["LQFP-48"])
    assert not _pkg_ok("SMAF", ["SMA"]) and not _pkg_ok("SOT-523", ["SOT-23"])
    # 换料费按种去重：同一扩展料号两个位置只收一次
    fee = fee_summary({"R1": ext_cheap, "R2": ext_cheap, "C1": basic})
    assert fee["unique_types"] == 2 and fee["economic_fee_cny_low"] == 20.0
    assert fee["standard_fee_cny"] == 16.0
    print("self-test OK: 基础库优先 / 扩展 ¥20 / unknown 明说 / 硬过滤 / 按种去重")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--offline", action="store_true", help="只读已有快照打印")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--boards", type=int, default=5, help="库存覆盖按几块板算")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if args.offline:
        if not RESULT_PATH.exists():
            print(f"无快照 {RESULT_PATH}，先联网跑一次", file=sys.stderr)
            return 2
        result = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        print(f"快照时间 {result['generated_at']}（离线，未刷新库存）")
    else:
        result = run_live(boards=args.boards)
    print_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
