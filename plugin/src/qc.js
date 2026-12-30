// pRoute 质检层标注 (插件侧): 与 delivery/qc_agent.py 同 schema proute-qc/1.
// AI 画板 -> annotate 标注最可能出问题处 -> AI 按 action 改 -> recheck 复检.
// 判定确定性, 热点未校准只标位置. 经 eda.sys_ExternalApi.register 暴露给
// 其他扩展/独立脚本/runApi: external.proute.annotate() / .recheck(prev)
'use strict';
// 输出契约与规则模式开关与 delivery/qc_agent.py 同口径:
// mode model(默认,GBM+共形,p已校准)|rule(三特征手写分数,未校准非概率)|both(模型判定+规则对照)
const QC_MODES = ['model', 'rule', 'both'];
const HAND_FEATURES = ['pindens_smooth_peak', 'cut19_ratio_mean', 'rudy_overflow_frac_pos'];
function qcContract(mode) {
  return { schema: 'proute-qc/1', contract_version: 1, producer: 'pRoute plugin v0.3.0', mode,
    p_definition: 'p_fast_success = P(FreeRouting 快速档 max_passes=3/180s 完整布通 | 布局/网表/规则/路由器/努力/种子); 非嘉立创布通保证',
    verdict_enum: ['pass', 'revise', 'abstain'],
    finding_required_fields: ['id', 'severity', 'kind', 'detail', 'action'],
    severity_enum: ['high', 'medium', 'low'],
    calibrated_fields: mode !== 'rule' ? ['p_fast_success', 'conformal_set'] : [],
    uncalibrated_fields: ['findings[kind=congestion_hotspot_uncalibrated]', 'rule_score'],
    abstain_semantics: 'verdict=abstain 时 p/rule_score 仅供参考, 调用方不得据此放行或否决',
    null_semantics: 'mode=rule 时 p_fast_success/conformal_set 为 null(规则分数不是概率)',
    model: { kind: 'gbm_struct44', train_n: 462, cal_n: 228, test_n: 231, test_auc: 0.851,
             a_tier_auc: 0.828, q: 0.6879, coverage_test: 0.883, coverage_median20: 0.897, ood_reference_n: 247 },
    rule: { kind: 'hand3_rankavg', features: HAND_FEATURES, test231_auc: 0.807, calibrated: false,
            bands: { 'pass>=': 0.66, 'revise<=': 0.33, else: 'abstain' },
            note: '组合事后选定有选择偏差; 分数经 247 板参考分布近似 CDF 映射, 非概率' } };
}
function qcRuleScore(features) {
  let ref = (typeof OOD_REF !== 'undefined') ? OOD_REF.stats : null;
  if (!ref && typeof require !== 'undefined') { try { ref = require('./ood.js').stats; } catch (e) {} }
  if (!ref || !features) return null;
  const cdfs = HAND_FEATURES.map(n => {
    const st = ref[n];
    const v = st.log ? Math.log1p(Math.max(features[n] || 0, 0)) : (features[n] || 0);
    const z = (v - st.median) / st.scale;
    return 1 / (1 + Math.exp(-1.702 * z));
  });
  return +(1 - cdfs.reduce((a, b) => a + b, 0) / cdfs.length).toFixed(3);
}
function qcRuleBand(score) { return score >= 0.66 ? 'pass' : (score <= 0.33 ? 'revise' : 'abstain'); }

function qcBoardExtentUm(board) {
  // 实机重建板可能读不到板框: 与 predict 一样退到引脚包围盒, 不许算出 NaN 热点
  const boundary = (board.boundary || []).filter(q => q && Number.isFinite(q[0]) && Number.isFinite(q[1]));
  const pts = boundary.length >= 2 ? boundary
    : (board.pins || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).map(p => [p.x, p.y]);
  if (!pts.length) return { x0: 0, x1: 0, y0: 0, y1: 0 };
  const bx = pts.map(q => q[0]), by = pts.map(q => q[1]);
  return { x0: Math.min(...bx), x1: Math.max(...bx), y0: Math.min(...by), y1: Math.max(...by) };
}
function qcHotspots(board, topk = 5, grid = 16) {
  const { x0, x1, y0, y1 } = qcBoardExtentUm(board);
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

function qcAnnotate(board, r, opts) {
  const mode = (opts && opts.mode) || 'model';
  if (!QC_MODES.includes(mode)) throw new Error('mode 必须是 model|rule|both, 收到 ' + mode);
  const score = mode === 'model' ? null : qcRuleScore(r.features);
  const p = r.p_fast_success;
  let pset = r.conformal_set;
  const findings = [];
  if (r.ood && r.ood.ood) {
    pset = '{0,1}';
    // 打包后 oodReasonText 与本文件同脚本; Node 测试时从 predict.js 取
    const qcOodText = (typeof oodReasonText !== 'undefined') ? oodReasonText : require('./predict.js').oodReasonText;
    findings.push({ id: 'ood', severity: 'high', kind: 'out_of_distribution',
      detail: qcOodText(r.ood),
      action: 'abstain: 不做判定, 交人工或直接高努力布线' });
  }
  let agreement = null;
  if (mode === 'rule') {
    const band = qcRuleBand(score);
    if (band === 'revise') findings.push({ id: 'low_rule_score', severity: 'high', kind: 'routability_rule',
      detail: `手写规则分数 ${score.toFixed(3)} <= 0.33(未校准, 非概率)`,
      action: '改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑' });
    else if (band === 'abstain' && !(r.ood && r.ood.ood))
      findings.push({ id: 'rule_uncertain', severity: 'medium', kind: 'routability_rule',
        detail: `手写规则分数 ${score.toFixed(3)} 落在中间带, 规则模式弃权`,
        action: '快速档先跑, 失败优先升级高努力; 或切 model 模式复检' });
  } else if (pset === '{0}') findings.push({ id: 'low_p', severity: 'high', kind: 'routability',
    detail: `快速档布通概率 p=${p.toFixed(3)}, 预测集 {0}`,
    action: '改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑' });
  else if (pset === '{0,1}' && !(r.ood && r.ood.ood))
    findings.push({ id: 'uncertain', severity: 'medium', kind: 'routability',
      detail: `p=${p.toFixed(3)} 落在共形不确定带, 预测集 {0,1} 弃权`,
      action: '快速档先跑, 失败优先升级高努力; 或先疏散热点再复检' });
  if (mode === 'both') {
    const band = qcRuleBand(score);
    const modelBand = pset === '{1}' ? 'pass' : (pset === '{0}' ? 'revise' : 'abstain');
    agreement = band === modelBand ? 'agree' : 'disagree';
    if (agreement === 'disagree' && band !== 'abstain' && modelBand !== 'abstain')
      findings.push({ id: 'rule_disagree', severity: 'medium', kind: 'rule_vs_model',
        detail: `手写规则分数 ${score.toFixed(3)}(${band}) 与模型判定 ${modelBand} 相反`,
        action: '以模型共形判定为准; 规则分歧提示特征分布或规则失明, 人工看一眼热点' });
  }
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
      kind: 'congestion_hotspot_uncalibrated',
      detail: `引脚密度热点格 ${h.cell_mm}mm, 格内 ${h.pins_in_cell} 引脚(未校准, 只标位置)`, ...h,
      action: `疏散 ${h.components.slice(0, 4).join(',')} 周边器件或给穿越网络留通道` });
  });
  const verdict = (r.ood && r.ood.ood) ? 'abstain'
    : (mode === 'rule' ? qcRuleBand(score) : (pset === '{1}' ? 'pass' : (pset === '{0}' ? 'revise' : 'abstain')));
  const ext = qcBoardExtentUm(board);
  return {
    schema: 'proute-qc/1', contract: qcContract(mode), mode, abstain: verdict === 'abstain',
    format: 'eda-plugin',
    board_mm: [+((ext.x1 - ext.x0) / 1000).toFixed(1),
               +((ext.y1 - ext.y0) / 1000).toFixed(1)],
    components: r.components, pins: r.pins,
    p_fast_success: mode === 'rule' ? null : +p.toFixed(3),
    conformal_set: mode === 'rule' ? null : pset, q: 0.6879,
    rule_score: score, rule_agreement: agreement,
    coverage_test: 0.883, coverage_median20: 0.897,
    ood: r.ood, rule_features: rules, triage_advice: r.triage_advice,
    findings, verdict,
    next: { pass: '放行快速档布线', revise: '画板 AI 按 findings 修改后调 recheck',
            abstain: '交人工或直接高努力, p 仅供参考' }[verdict],
    caliber: 'p=FreeRouting 快速档布通概率(千板版 train462, test AUC 0.851), 非嘉立创布通保证; 热点未校准只标位置',
  };
}

function qcRecheck(prev, board, r, opts) {
  const cur = qcAnnotate(board, r, opts || { mode: prev.mode || 'model' });
  const prevIds = new Set((prev.findings || []).map(f => f.id));
  const curIds = new Set(cur.findings.map(f => f.id));
  return { schema: 'proute-qc/1', contract: cur.contract, mode: cur.mode,
    recheck: true, abstain: cur.abstain,
    p_before: prev.p_fast_success ?? null, p_after: cur.p_fast_success,
    p_delta: (cur.p_fast_success != null && prev.p_fast_success != null)
      ? +(cur.p_fast_success - prev.p_fast_success).toFixed(3) : null,
    rule_score_before: prev.rule_score ?? null, rule_score_after: cur.rule_score,
    rule_score_delta: (cur.rule_score != null && prev.rule_score != null)
      ? +(cur.rule_score - prev.rule_score).toFixed(3) : null,
    verdict_before: prev.verdict, verdict_after: cur.verdict,
    findings_resolved: [...prevIds].filter(id => !curIds.has(id)).sort(),
    findings_new: [...curIds].filter(id => !prevIds.has(id)).sort(),
    findings_remaining: [...curIds].filter(id => prevIds.has(id)).sort(),
    current: cur };
}

if (typeof module !== 'undefined') module.exports = { qcAnnotate, qcRecheck, qcHotspots, qcBoardExtentUm, qcContract, qcRuleScore, qcRuleBand };
