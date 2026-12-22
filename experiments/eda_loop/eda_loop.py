#!/usr/bin/env python3
"""pRoute EDA 闭环演示核心: 基线布局 -> RUDY 预测 -> 决策输入 -> 执行计划.

板: 嘉立创 EDA 新建测试工程 pRoute-eda-loop-1797900826, 24 器件
(U1 NE555DR / U2 AMS1117-3.3 / Q1,Q2 2N7002 / R1-R12 0603 / C1-C8 0603),
15 网络, 原理图 Source 接口放置+连线, importChanges 导入 PCB.
本脚本只做本地计算: 定义构造基线布局 (一簇 8 件挤在板心, 其余网格),
算 RUDY 拥塞与 HPWL, 生成 llm_decision.py 的预测输入 JSON,
并给出执行器槽位 (把热点簇器件移到空闲网格位).
EDA 写回与 DRC 由 stage 脚本在 HK 电脑上经 lceda-pro CLI 完成.
坐标: PCB mil, 板框定义 40x30mm = 1575x1181 mil, 原点左下.
RUDY 口径: 128x96 网格, 每网络在引脚包围盒内均匀摊密度
density = HPWL_net / bbox_area (1/mm), 引脚位置用器件中心近似.
布通概率是未标定代理: 1 - 2.5*frac(RUDY>0.35) - 0.5*frac(RUDY>0.20),
与 LLM 决策层原型同公式, 明说不是实测布通率.
"""
from __future__ import annotations
import json, math
from pathlib import Path

BOARD_W_MM, BOARD_H_MM = 40.0, 30.0
MIL = 39.3701
FOOTPRINT = {'U1': 'SOP-8', 'U2': 'SOT-223', 'Q1': 'SOT-23', 'Q2': 'SOT-23'}
PIN_COUNT = {'U1': 8, 'U2': 4, 'Q1': 3, 'Q2': 3}
REFS = ['U1', 'U2', 'Q1', 'Q2'] + [f'R{i}' for i in range(1, 13)] + [f'C{i}' for i in range(1, 9)]
NETS = {
    'VCC3V3': ['U2-2', 'U2-4', 'U1-8', 'U1-4', 'R1-1', 'R3-1', 'C2-1', 'C3-1'],
    'VIN5V': ['U2-3', 'R4-1', 'C4-1'],
    'GND': ['U1-1', 'U2-1', 'Q1-2', 'Q2-2', 'C1-2', 'C2-2', 'C3-2', 'C4-2', 'C5-2', 'R12-2'],
    'DISCH': ['U1-7', 'R1-2', 'R2-1'],
    'TIMING': ['U1-6', 'U1-2', 'R2-2', 'C1-1'],
    'CONT': ['U1-5', 'C5-1'],
    'OUT555': ['U1-3', 'R7-1', 'R8-1'],
    'GATE1': ['R7-2', 'Q1-1', 'R9-1'],
    'GATE2': ['R8-2', 'Q2-1', 'R10-1'],
    'DRAIN1': ['Q1-3', 'R11-1', 'C6-1'],
    'DRAIN2': ['Q2-3', 'R12-1', 'C7-1'],
    'AUX1': ['R3-2', 'R5-1', 'C6-2'],
    'AUX2': ['R4-2', 'R6-1', 'C7-2'],
    'AUX3': ['R5-2', 'R9-2', 'C8-1', 'R11-2'],
    'AUX4': ['R6-2', 'R10-2', 'C8-2'],
}
CLUSTER = ['R5', 'R6', 'R7', 'R8', 'R11', 'C6', 'C7', 'C8']  # 构造基线: 挤在板心的一簇

def baseline_layout() -> dict[str, tuple[float, float]]:
    """mm 坐标. 非簇器件 4 列网格; 簇器件板心 60mil 间距挤放 (构造基线, 非人工布局)."""
    pos = {}
    others = [r for r in REFS if r not in CLUSTER]
    for i, r in enumerate(others):
        pos[r] = (5.0 + (i % 4) * 10.0, 25.0 - (i // 4) * 6.5)
    for i, r in enumerate(CLUSTER):
        pos[r] = (18.5 + (i % 4) * 1.52, 14.2 - (i // 4) * 1.52)  # 60 mil 间距
    return pos

def target_slots() -> dict[str, tuple[float, float]]:
    """执行器槽位: 簇器件移到板面空闲网格位 (与非簇器件不重叠, 间距 >= 5mm)."""
    # 槽位: 按 LLM 决策方向约束 (R7/R8/C7/C8 向北散开, R5/R6/R11/C6 向南)
    # 在空闲网格位上做 HPWL 局部搜索选出, 此处冻结结果
    return {'R7': (10.0, 21.75), 'R8': (15.0, 21.75), 'C7': (25.0, 15.25),
            'C8': (20.0, 15.25), 'R5': (30.0, 8.75), 'R6': (20.0, 12.0),
            'R11': (25.0, 8.75), 'C6': (30.0, 12.0)}

def hpwl(pos) -> float:
    total = 0.0
    for pins in NETS.values():
        xs = [pos[p.rsplit('-', 1)[0]][0] for p in pins]
        ys = [pos[p.rsplit('-', 1)[0]][1] for p in pins]
        total += (max(xs) - min(xs)) + (max(ys) - min(ys))
    return total

def rudy(pos, nx=128, ny=96):
    grid = [[0.0] * nx for _ in range(ny)]
    cw, ch = BOARD_W_MM / nx, BOARD_H_MM / ny
    for pins in NETS.values():
        xs = [pos[p.rsplit('-', 1)[0]][0] for p in pins]
        ys = [pos[p.rsplit('-', 1)[0]][1] for p in pins]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        w, h = max(x1 - x0, cw), max(y1 - y0, ch)
        dens = ((x1 - x0) + (y1 - y0)) / (w * h)
        ix0, ix1 = int(x0 / cw), min(nx - 1, int(x1 / cw))
        iy0, iy1 = int(y0 / ch), min(ny - 1, int(y1 / ch))
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                grid[iy][ix] += dens / 5.0  # 归一化: 2 层 / 0.4mm 有效线距 = 5 tracks/mm 容量
    flat = sorted(v for row in grid for v in row)
    n = len(flat)
    stats = {
        'rudy_mean': sum(flat) / n,
        'rudy_p90': flat[int(0.90 * n)],
        'rudy_p99': flat[int(0.99 * n)],
        'rudy_max': flat[-1],
        'frac_cells_rudy_gt_0.20': sum(1 for v in flat if v > 0.20) / n,
        'frac_cells_rudy_gt_0.35': sum(1 for v in flat if v > 0.35) / n,
    }
    # 贪心取峰, 峰间隔 >= 10 格
    cells = sorted(((grid[iy][ix], ix, iy) for iy in range(ny) for ix in range(nx)), reverse=True)
    peaks = []
    for v, ix, iy in cells:
        if all(abs(ix - px) + abs(iy - py) >= 10 for _, px, py in peaks):
            peaks.append((v, ix, iy))
        if len(peaks) >= 5:
            break
    hotspots = []
    for v, ix, iy in peaks:
        x, y = (ix + 0.5) * cw, (iy + 0.5) * ch
        nearby = [r for r in REFS if math.hypot(pos[r][0] - x, pos[r][1] - y) <= 4.0]
        hotspots.append({'x_mm': round(x, 2), 'y_mm': round(y, 2), 'radius_mm': 2.0,
                         'severity': round(min(1.0, v / (v + stats['rudy_p99'])), 3),
                         'rudy_peak': round(v, 3), 'nearby_refs': nearby})
    return stats, hotspots

def prediction_json(pos) -> dict:
    stats, hotspots = rudy(pos)
    proxy = max(0.0, min(1.0, 1 - 2.5 * stats['frac_cells_rudy_gt_0.35']
                             - 0.5 * stats['frac_cells_rudy_gt_0.20']))
    return {
        'schema_version': 'proute.prediction/1',
        'board': {
            'id': 'pRoute-eda-loop-1797900826',
            'source': 'JLCEDA Pro V4.1.128 new test project, Source-API schematic, importChanges to PCB; baseline layout is a constructed clustered layout (8 parts squeezed at board center), not a human layout',
            'layers': 2, 'width_mm': BOARD_W_MM, 'height_mm': BOARD_H_MM,
            'components': [{'ref': r, 'footprint': FOOTPRINT.get(r, '0603'),
                            'x_mm': pos[r][0], 'y_mm': pos[r][1], 'side': 'front',
                            'rotation_deg': 0.0, 'pin_count': PIN_COUNT.get(r, 2)} for r in REFS],
            'nets': [{'name': k, 'pins': v} for k, v in NETS.items()],
        },
        'constraints': {'locked_refs': ['U1', 'U2'],
                        'notes': ['U1/U2 are the timing/regulator anchors, keep fixed this round',
                                  'board outline not yet drawn in EDA; 40x30mm is the demo frame']},
        'prediction': {
            'routability_probability': round(proxy, 3),
            'confidence': 0.35,
            'congestion_hotspots': hotspots,
            'per_component_confidence': {},
            'model': {'name': 'RUDY congestion (real computation) + uncalibrated routability proxy',
                      'note': 'no routability head yet; proxy formula in provenance'},
            'congestion_stats': {k: round(v, 4) for k, v in stats.items()},
        },
        'iteration': {'round': 0, 'history': [],
                      'stop_criteria': ['routability_probability >= 0.85',
                                        'no hotspot severity > 0.65',
                                        'PCB DRC clearance violations = 0 after writeback']},
        'provenance': {
            'real': ['24 components / 15 nets / pin nets read back from JLCEDA PCB after importChanges',
                     'schematic DRC 0 after reopen+activate; PCB DRC 58 connection errors = all 58 pads unrouted, 0 clearance'],
            'computed': ['RUDY on 128x96 grid, net density = HPWL/bbox_area normalized by track capacity 5/mm (2 layers, 0.4mm effective pitch), pin position approximated by component center',
                         'hotspots: greedy peaks, min separation 10 cells, severity = peak/(peak+p99)',
                         f'baseline HPWL {hpwl(pos):.1f} mm'],
            'constructed_proxy': [f'routability_probability={proxy:.3f}: formula 1-2.5*frac(RUDY>0.35)-0.5*frac(RUDY>0.20), uncalibrated, not a measured routability',
                                  'confidence=0.35: hand-set low, RUDY-only prediction on a constructed baseline',
                                  'baseline layout constructed for the demo: R5/R6/R7/R8/R11/C6/C7/C8 squeezed at 60mil pitch at board center'],
        },
    }

if __name__ == '__main__':
    pos = baseline_layout()
    stats, hotspots = rudy(pos)
    print('baseline HPWL %.1f mm' % hpwl(pos))
    print(json.dumps(stats, indent=1))
    print(json.dumps(hotspots, indent=1))
    after = dict(pos); after.update(target_slots())
    s2, h2 = rudy(after)
    print('after HPWL %.1f mm' % hpwl(after))
    print(json.dumps(s2, indent=1))
    print(json.dumps(h2, indent=1))
    out = Path(__file__).with_name('prediction_input.json')
    out.write_text(json.dumps(prediction_json(pos), ensure_ascii=False, indent=1), encoding='utf-8')
    print('wrote', out)
