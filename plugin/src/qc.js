// pRoute 质检层标注 (插件侧): 与 delivery/qc_agent.py 同 schema proute-qc/1.
// AI 画板 -> annotate 标注最可能出问题处 -> AI 按 action 改 -> recheck 复检.
// 判定确定性, 热点未校准只标位置. 经 eda.sys_ExternalApi.register 暴露给
// 其他扩展/独立脚本/runApi: external.proute.annotate() / .recheck(prev)
'use strict';

function qcHotspots(board, topk = 5, grid = 16) {
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  const x0 = Math.min(...bx), x1 = Math.max(...bx), y0 = Math.min(...by), y1 = Math.max(...by);
  const cw = (x1 - x0) / grid, ch = (y1 - y0) / grid, cells = {};
  for (const pin of board.pins) {
    const i = cw ? Math.min(grid - 1, Math.max(0, Math.floor((pin.x - x0) / cw))) : 0;
    const j = ch ? Math.min(grid - 1, Math.max(0, Math.floor((pin.y - y0) / ch))) : 0;
    (cells[i + ',' + j] = cells[i + ',' + j] || []).push(pin);
  }
  return Object.entries(cells).sort((a, b) => b[1].length - a[1].length).slice(0, topk)
    .map(([key, pins]) => {
      const [i, j] = key.split(',').map(Number);
      return {
        cell_mm: [+((x0 + (i + .5) * cw) / 1000).toFixed(1), +((y0 + (j + .5) * ch) / 1000).toFixed(1)],
        pins_in_cell: pins.length,
        components: [...new Set(pins.map(p => String(p.comp)))].slice(0, 8),
        nets: [...new Set(pins.map(p => p.net).filter(Boolean))].slice(0, 8),
      };
    });
}

function qcAnnotate(board, r) {
  const p = r.p_fast_success;
  let pset = r.conformal_set;
  const findings = [];
  if (r.ood && r.ood.ood) {
    pset = '{0,1}';
    findings.push({ id: 'ood', severity: 'high', kind: 'out_of_distribution',
      detail: r.ood.geometry_reason || '特征超出 OOD 参考分布(247板)',
      action: 'abstain: 不做判定, 交人工或直接高努力布线' });
  }
  if (pset === '{0}') findings.push({ id: 'low_p', severity: 'high', kind: 'routability',
    detail: `快速档布通概率 p=${p.toFixed(3)}, 预测集 {0}`,
    action: '改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑' });
  else if (pset === '{0,1}' && !(r.ood && r.ood.ood))
    findings.push({ id: 'uncertain', severity: 'medium', kind: 'routability',
      detail: `p=${p.toFixed(3)} 落在共形不确定带, 预测集 {0,1} 弃权`,
      action: '快速档先跑, 失败优先升级高努力; 或先疏散热点再复检' });
  const rules = r.rule_features || {};
  if (!rules.rule_pitch_mm) findings.push({ id: 'rule_unknown', severity: 'medium', kind: 'rules',
    detail: '未读到设计规则, 模型对规则失明',
    action: '画板 AI 补报线宽/间距/过孔, 或确认规则不严于 0.45mm pitch 假设' });
  else if (rules.rule_pitch_ratio_vs_model > 1.2)
    findings.push({ id: 'rule_tight', severity: 'medium', kind: 'rules',
      detail: `规则 pitch 比模型容量假设严 ${rules.rule_pitch_ratio_vs_model} 倍`,
      action: '实际可布通性低于 p, 考虑放宽规则或预留通道' });
  qcHotspots(board).forEach((h, k) => {
    if (k === 0 || h.pins_in_cell >= 8) findings.push({
      id: 'hotspot_' + k, severity: k ? 'medium' : 'high',
      kind: 'congestion_hotspot_uncalibrated', ...h,
      action: `疏散 ${h.components.slice(0, 4).join(',')} 周边器件或给穿越网络留通道` });
  });
  const verdict = (r.ood && r.ood.ood) ? 'abstain' : (pset === '{1}' ? 'pass' : 'revise');
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  return {
    schema: 'proute-qc/1', format: 'eda-plugin',
    board_mm: [+((Math.max(...bx) - Math.min(...bx)) / 1000).toFixed(1),
               +((Math.max(...by) - Math.min(...by)) / 1000).toFixed(1)],
    components: r.components, pins: r.pins,
    p_fast_success: +p.toFixed(3), conformal_set: pset, q: 0.6734,
    coverage_test: 0.870, coverage_median20: 0.903,
    ood: r.ood, rule_features: rules, triage_advice: r.triage_advice,
    findings, verdict,
    next: { pass: '放行快速档布线', revise: '画板 AI 按 findings 修改后调 recheck',
            abstain: '交人工或直接高努力, p 仅供参考' }[verdict],
    caliber: 'p=FreeRouting 快速档布通概率(千板版 train462, test AUC 0.839), 非嘉立创布通保证; 热点未校准只标位置',
  };
}

function qcRecheck(prev, board, r) {
  const cur = qcAnnotate(board, r);
  const prevIds = new Set((prev.findings || []).map(f => f.id));
  const curIds = new Set(cur.findings.map(f => f.id));
  return { schema: 'proute-qc/1', mode: 'recheck',
    p_before: prev.p_fast_success, p_after: cur.p_fast_success,
    p_delta: +(cur.p_fast_success - (prev.p_fast_success || 0)).toFixed(3),
    verdict_before: prev.verdict, verdict_after: cur.verdict,
    findings_resolved: [...prevIds].filter(id => !curIds.has(id)).sort(),
    findings_new: [...curIds].filter(id => !prevIds.has(id)).sort(),
    findings_remaining: [...curIds].filter(id => prevIds.has(id)).sort(),
    current: cur };
}

if (typeof module !== 'undefined') module.exports = { qcAnnotate, qcRecheck, qcHotspots };
