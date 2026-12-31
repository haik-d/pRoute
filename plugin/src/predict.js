// pRoute 预测核心: 44 结构特征 + GBM, 与 delivery/struct_features.py 同口径移植.
// 输入 board: {layers, boundary:[[x,y]...](um), components:[{id,x,y,rot,side}],
//              pins:[{comp,num,x,y,net}]}
// 器件密度 bbox 由该器件焊盘包围盒近似 (Python .eprj3 路径同此; DSN 路径用
// footprint outline, 两者 devdens 略有差, 见 plugin/README.md).
'use strict';
const G = 128, PITCH = 0.45;
const POWER_RE = /(GND|VCC|VDD|VSS|VBAT|VBUS|VIN|VOUT|PWR|EARTH|3V3|5V|12V|1V8|2V5|V33|V18|V3V3|\+\d+V)/i;

function percentile(sorted, q) { // numpy linear
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * q / 100, lo = Math.floor(pos), hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}
function pctOf(arr, q) { return percentile([...arr].sort((a, b) => a - b), q); }
function mean(a) { return a.reduce((s, v) => s + v, 0) / Math.max(a.length, 1); }

class Grid {
  constructor(pts) {
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    this.x0 = Math.min(...xs); this.x1 = Math.max(...xs);
    this.y0 = Math.min(...ys); this.y1 = Math.max(...ys);
    const w = Math.max(this.x1 - this.x0, 1), h = Math.max(this.y1 - this.y0, 1);
    this.scale = (G - 4) / Math.max(w, h); this.cell = 1 / this.scale;
    this.ox = (G - w * this.scale) / 2; this.oy = (G - h * this.scale) / 2;
  }
  xy(x, y) { return [this.ox + (x - this.x0) * this.scale, G - 1 - (this.oy + (y - this.y0) * this.scale)]; }
  rectAdd(img, xa, ya, xb, yb, val) {
    const [ca, ra] = this.xy(xa, ya), [cb, rb] = this.xy(xb, yb);
    const c0 = Math.max(Math.floor(Math.min(ca, cb)), 0), c1 = Math.min(Math.ceil(Math.max(ca, cb)), G);
    const r0 = Math.max(Math.floor(Math.min(ra, rb)), 0), r1 = Math.min(Math.ceil(Math.max(ra, rb)), G);
    for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) img[r * G + c] += val;
  }
  pointAdd(img, x, y, val = 1) {
    const [c, r] = this.xy(x, y), ci = Math.round(c), ri = Math.round(r);
    if (ci >= 0 && ci < G && ri >= 0 && ri < G) img[ri * G + ci] += val;
  }
}
function blur3(img) {
  const k = [0.25, 0.5, 0.25], tmp = new Float64Array(G * G), out = new Float64Array(G * G);
  const at = (a, r, c) => a[Math.min(Math.max(r, 0), G - 1) * G + Math.min(Math.max(c, 0), G - 1)];
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++)
    tmp[r * G + c] = k[0] * at(img, r, c - 1) + k[1] * at(img, r, c) + k[2] * at(img, r, c + 1);
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++)
    out[r * G + c] = k[0] * at(tmp, r - 1, c) + k[1] * at(tmp, r, c) + k[2] * at(tmp, r + 1, c);
  return out;
}
function boardMask(grid, boundary) {
  const mask = new Uint8Array(G * G);
  if (boundary.length < 3) { const t = new Float64Array(G * G); grid.rectAdd(t, grid.x0, grid.y0, grid.x1, grid.y1, 1); t.forEach((v, i) => mask[i] = v > 0 ? 1 : 0); return mask; }
  const poly = boundary.map(p => grid.xy(p[0], p[1]));
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++) {
    const cc = c + 0.5, rr = r + 0.5; let inside = false;
    for (let i = 0; i < poly.length; i++) {
      const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length];
      if (y1 === y2) continue;
      if (((y1 > rr) !== (y2 > rr)) && cc < (x2 - x1) * (rr - y1) / (y2 - y1) + x1) inside = !inside;
    }
    mask[r * G + c] = inside ? 1 : 0;
  }
  return mask;
}

function structFeatures(board) {
  const boundary = board.boundary && board.boundary.length >= 2 ? board.boundary
    : (() => { const xs = board.pins.map(p => p.x), ys = board.pins.map(p => p.y);
        return [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]]; })();
  const grid = new Grid(boundary), mask = boardMask(grid, boundary);
  const dev = new Float64Array(G * G), pin = new Float64Array(G * G);
  const pinsByComp = {};
  for (const p of board.pins) (pinsByComp[p.comp] = pinsByComp[p.comp] || []).push(p);
  for (const c of board.components) {
    if (c.bbox) { grid.rectAdd(dev, c.bbox[0], c.bbox[1], c.bbox[2], c.bbox[3], 1); continue; }
    const ps = pinsByComp[c.id] || [];
    if (!ps.length) { grid.pointAdd(dev, c.x, c.y); continue; }
    const xs = ps.map(p => p.x), ys = ps.map(p => p.y);
    grid.rectAdd(dev, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), 1);
  }
  for (const p of board.pins) grid.pointAdd(pin, p.x, p.y);
  const pinBlur = blur3(pin);
  const layers = Math.max(board.layers || 2, 1), cap = layers / PITCH;
  const nets = {};
  if (board.nets) for (const [n, ps] of Object.entries(board.nets)) nets[n] = ps.map(q => ({ x: q[0], y: q[1] }));
  else for (const p of board.pins) if (p.net) (nets[p.net] = nets[p.net] || []).push(p);
  const sig = Object.entries(nets).filter(([n, ps]) => ps.length >= 2 && !POWER_RE.test(n)).map(([, ps]) => ps);
  const bx = boundary.map(p => p[0]), by = boundary.map(p => p[1]);
  const x0 = Math.min(...bx), x1 = Math.max(...bx), y0 = Math.min(...by), y1 = Math.max(...by);
  const wMm = (x1 - x0) / 1000, hMm = (y1 - y0) / 1000, GG = 64;
  const rudy = new Float64Array(GG * GG), pinrudy = new Float64Array(GG * GG);
  const cw = (x1 - x0) / GG, chh = (y1 - y0) / GG;
  const clip = (v, hi) => Math.min(Math.max(v, 0), hi);
  for (const ps of sig) {
    const xs = ps.map(p => p.x), ys = ps.map(p => p.y);
    const bw = Math.max(Math.max(...xs) - Math.min(...xs), cw), bh = Math.max(Math.max(...ys) - Math.min(...ys), chh);
    const demand = ((bw + bh) / 1000) / ((bw / 1000) * (bh / 1000));
    const c0 = clip(Math.floor((Math.min(...xs) - x0) / cw), GG - 1), c1 = clip(Math.floor((Math.max(...xs) - x0) / cw), GG - 1);
    const r0 = clip(Math.floor((Math.min(...ys) - y0) / chh), GG - 1), r1 = clip(Math.floor((Math.max(...ys) - y0) / chh), GG - 1);
    const pr = demand * ps.length / Math.max((bw + bh) / 1000, 1e-9);
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) { rudy[r * GG + c] += demand; pinrudy[r * GG + c] += pr; }
  }
  const f = {};
  for (const [nm, m] of [['rudy', rudy], ['pinrudy', pinrudy]]) {
    const flat = [...m], sorted = [...flat].sort((a, b) => a - b);
    for (const q of [50, 75, 90, 95, 99]) f[`${nm}_p${q}`] = percentile(sorted, q);
    f[`${nm}_peak`] = sorted[sorted.length - 1];
    const k = Math.max(Math.floor(0.01 * flat.length), 1);
    f[`${nm}_top1pct_mean`] = mean(sorted.slice(-k));
  }
  for (const t of [0.5, 0.8, 1.0, 1.5]) f[`rudy_over_${t}cap_frac`] = mean([...rudy].map(v => v > t * cap ? 1 : 0));
  const ov = [...rudy].map(v => Math.max(v - cap, 0));
  f.rudy_overflow_p95 = pctOf(ov, 95);
  f.rudy_overflow_frac_pos = mean(ov.map(v => v > 0 ? 1 : 0));
  for (const [nm, img] of [['devdens', dev], ['pindens', pinBlur]]) {
    const m = []; for (let i = 0; i < G * G; i++) if (mask[i]) m.push(img[i]);
    const vals = m.length ? m : [...img];
    f[`${nm}_p95`] = pctOf(vals, 95); f[`${nm}_p99`] = pctOf(vals, 99);
    f[`${nm}_peak`] = Math.max(...vals);
    const sm = blur3(blur3(img)); let peak = -Infinity;
    for (let i = 0; i < G * G; i++) if (!m.length || mask[i]) peak = Math.max(peak, sm[i]);
    f[`${nm}_smooth_peak`] = peak;
  }
  const ratios = [], crossd = [];
  for (const [axis, lo, hi, lenMm] of [[0, x0, x1, hMm], [1, y0, y1, wMm]]) {
    for (let i = 0; i < 19; i++) {
      const q = 0.05 + i * (0.9 / 18), c = lo + q * (hi - lo); let cc = 0;
      for (const ps of sig) {
        const k = ps.filter(p => (axis === 0 ? p.x : p.y) < c).length;
        if (k > 0 && k < ps.length) cc += Math.min(k, ps.length - k);
      }
      ratios.push(lenMm > 0 ? cc / (lenMm / PITCH * layers) : 0);
      crossd.push(lenMm > 0 ? cc / lenMm : 0);
    }
  }
  f.cut19_ratio_max = Math.max(...ratios); f.cut19_ratio_p90 = pctOf(ratios, 90);
  f.cut19_ratio_mean = mean(ratios);
  f.cut19_ratio_std = Math.sqrt(mean(ratios.map(v => (v - f.cut19_ratio_mean) ** 2)));
  f.cut19_top2_mean = mean([...ratios].sort((a, b) => a - b).slice(-2));
  f.cut19_cross_per_mm_max = Math.max(...crossd);
  f.cut19_frac_over08 = mean(ratios.map(v => v > 0.8 ? 1 : 0));
  // 引脚可达性
  const pins = board.pins, nnOther = [];
  for (let i = 0; i < pins.length; i++) {
    let best = Infinity;
    for (let j = 0; j < pins.length; j++) {
      if (i === j || pins[j].comp === pins[i].comp) continue;
      const d = Math.hypot(pins[i].x - pins[j].x, pins[i].y - pins[j].y);
      if (d < best) best = d;
    }
    nnOther.push(best / 1000);
  }
  const finite = nnOther.filter(Number.isFinite);
  for (const t of [0.3, 0.5, 0.8, 1.27]) f[`pin_nn_frac_lt${t}`] = mean(nnOther.map(v => v < t ? 1 : 0));
  f.pin_nn_p25 = pctOf(finite, 25);
  const edge = pins.map(p => {
    let best = Infinity;
    for (let i = 0; i < boundary.length; i++) {
      const a = boundary[i], b = boundary[(i + 1) % boundary.length];
      const abx = b[0] - a[0], aby = b[1] - a[1], L2 = abx * abx + aby * aby;
      const t = L2 === 0 ? 0 : Math.min(Math.max(((p.x - a[0]) * abx + (p.y - a[1]) * aby) / L2, 0), 1);
      best = Math.min(best, Math.hypot(p.x - (a[0] + t * abx), p.y - (a[1] + t * aby)));
    }
    return best / 1000;
  });
  f.pin_edge_frac_lt05 = mean(edge.map(v => v < 0.5 ? 1 : 0));
  f.pin_edge_frac_lt2 = mean(edge.map(v => v < 2 ? 1 : 0));
  const atPin = pins.map(p => {
    const c = clip(Math.floor((p.x - x0) / cw), GG - 1), r = clip(Math.floor((p.y - y0) / chh), GG - 1);
    return rudy[r * GG + c];
  });
  f.pin_in_overflow_frac = mean(atPin.map(v => v > cap ? 1 : 0));
  f.pin_rudy_at_pin_p90 = pctOf(atPin, 90);
  // 拥塞热点: rudy 64x64 峰值格中心 (um)
  let peakIdx = 0; rudy.forEach((v, i) => { if (v > rudy[peakIdx]) peakIdx = i; });
  const hotspot = { x: x0 + ((peakIdx % GG) + 0.5) * cw, y: y0 + (Math.floor(peakIdx / GG) + 0.5) * chh, rudy: rudy[peakIdx], cap };
  return { features: f, hotspot, rudy64: [...rudy], cap, extent: { x0, x1, y0, y1 }, boundary_effective: boundary };
}

const Q = 0.6879; // 千板版: train462拟合, cal228 split conformal, test231覆盖0.883(名义0.90), 20次重复中位0.897, 弃权26.4%
const _OOD = (typeof OOD_REF !== 'undefined') ? OOD_REF
  : (typeof require !== 'undefined' ? require('./ood.js') : null);
function oodAssess(features, board) {
  if (!_OOD) return { ood: false, score: null, exceed: null, reason: [], worst_features: [], geometry_reason: null };
  let sum = 0, exceed = 0; const worst = [];
  for (const n of _OOD.features) {
    const st = _OOD.stats[n];
    let v = features[n] ?? 0; if (st.log) v = Math.log1p(Math.max(v, 0));
    const z = (v - st.median) / st.scale;
    sum += Math.min(z * z, 25);
    if (v < st.lo || v > st.hi) { exceed++; worst.push([Math.abs(z), n]); }
  }
  const score = Math.sqrt(sum / _OOD.features.length);
  // reason 与判定同源: score 是 44 特征 z 分数 RMS, exceed=0 时合起来仍可超限
  const reason = [];
  if (score > _OOD.threshold_score) reason.push('score');
  if (exceed > _OOD.threshold_exceed) reason.push('exceed');
  let ood = reason.length > 0;
  let geo = null;
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  const wMm = (Math.max(...bx) - Math.min(...bx)) / 1000, hMm = (Math.max(...by) - Math.min(...by)) / 1000;
  const aspect = Math.max(wMm, hMm) / Math.max(Math.min(wMm, hMm), 1e-9);
  const cellUm = Math.max(wMm, hMm) * 1000 / 124;
  if (aspect >= 4) { ood = true; geo = `长宽比 ${aspect.toFixed(1)}>=4 长条板`; reason.push('geometry'); }
  else if (cellUm > 1000) { ood = true; geo = `网格格边长 ${cellUm.toFixed(0)}um>1000um`; reason.push('geometry'); }
  worst.sort((a, b) => b[0] - a[0]);
  return { ood, score: +score.toFixed(3), exceed, reason, threshold_score: +_OOD.threshold_score.toFixed(3),
           threshold_exceed: _OOD.threshold_exceed, worst_features: worst.slice(0, 5).map(w => w[1]),
           geometry_reason: geo };
}
function oodReasonText(ood) {
  // OOD 原因一句说清, iframe/index/qc 共用口径 (iframe 独立页面内复制同逻辑)。
  // 旧结果无 reason 时按 score/exceed/geometry_reason 现推, 不报「0 个越界」充原因。
  if (!ood || !ood.ood) return '';
  const reason = (Array.isArray(ood.reason) && ood.reason.length) ? ood.reason : [
    ...(ood.score != null && ood.threshold_score != null && ood.score > ood.threshold_score ? ['score'] : []),
    ...(ood.exceed != null && ood.threshold_exceed != null && ood.exceed > ood.threshold_exceed ? ['exceed'] : []),
    ...(ood.geometry_reason ? ['geometry'] : []),
  ];
  const parts = [];
  if (reason.includes('score')) parts.push(ood.exceed === 0
    ? `单个特征都没越界，合起来的偏离分数 ${ood.score} 超过参考上限 ${ood.threshold_score}`
    : `有 ${ood.exceed} 个特征越界，偏离分数 ${ood.score} 超过参考上限 ${ood.threshold_score}`);
  else if (reason.includes('exceed')) parts.push(`有 ${ood.exceed} 个特征越界`);
  if (reason.includes('geometry')) parts.push(ood.geometry_reason || '板子形状超出参考范围');
  return parts.length ? parts.join('；') : '特征超出 OOD 参考分布(247板)';
}
function ruleFeatures(board) {
  // 规则辅助量, 不进GBM: board.rules 由入口尽力读取, 缺失明标 unknown
  const r = board.rules || {};
  const pitchMm = (r.width_um && r.clearance_um) ? (r.width_um + r.clearance_um) / 1000 : null;
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  const area = Math.max((Math.max(...bx) - Math.min(...bx)) * (Math.max(...by) - Math.min(...by)), 1);
  let koArea = 0; const kos = board.keepouts || [];
  for (const k of kos) koArea += Math.abs(k[2] - k[0]) * Math.abs(k[3] - k[1]);
  return { rule_width_um: r.width_um ?? null, rule_clearance_um: r.clearance_um ?? null,
    rule_via_diam_um: r.via_diam_um ?? null,
    rule_pitch_mm: pitchMm ? +pitchMm.toFixed(3) : null,
    rule_pitch_ratio_vs_model: pitchMm ? +(pitchMm / PITCH).toFixed(3) : null,
    keepout_count: kos.length, keepout_area_frac: +Math.min(koArea / area, 1).toFixed(4),
    rule_known: !!pitchMm,
    rule_caution: pitchMm ? (pitchMm / PITCH >= 0.7 && pitchMm / PITCH <= 1.5 ? null
      : '规则 pitch 与模型容量假设差 >1.5 倍, 概率仅供参考')
      : '未读到设计规则, 模型对规则失明, 概率仅供参考' };
}
function predict(board, model) {
  const { features, hotspot, rudy64, cap, extent, boundary_effective } = structFeatures(board);
  let F = model.init;
  for (const st of model.stumps) {
    const c = model.features[st.j]; let v = features[c] ?? 0;
    if (model.log_features.includes(c)) v = Math.log1p(Math.max(v, 0));
    F += model.lr * (v <= st.thr ? st.lv : st.rv);
  }
  const p = 1 / (1 + Math.exp(-F));
  const ood = oodAssess(features, board);
  let set = (1 - Q < p && p < Q) ? '{0,1}' : (p >= Q ? '{1}' : '{0}');
  let advice = { '{0,1}': '不确定: 快速档先跑, 失败优先升级高努力', '{1}': '快速档大概率成功', '{0}': '快速档大概率失败, 直接高努力或改布局' }[set];
  if (ood.ood) { set = '{0,1}'; advice = 'OOD 弃权: 特征超出 OOD 参考分布(247板), p 仅供参考, 不做 triage 判定'; }
  return { p_fast_success: p, confidence_0_100: p * 100, conformal_set: set, triage_advice: advice,
           components: board.components.length, pins: board.pins.length, layers: board.layers || 2,
           hotspot, rudy64, cap, extent, boundary_effective, features, ood, rule_features: ruleFeatures(board),
           conformal_coverage_test: 0.883, conformal_coverage_median20: 0.897 };
}
if (typeof module !== 'undefined') module.exports = { structFeatures, predict, Q, oodAssess, oodReasonText, ruleFeatures };
