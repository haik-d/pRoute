// pRoute 嘉立创EDA专业版扩展入口. PCB 页菜单「pRoute 布线前预测」点开跑.
// 读当前 PCB: 器件/焊盘(坐标+网络)/板框(layer 11)/铜层数, 纯本地计算, 不联网不写板.
// API 依据 prodocs.lceda.cn 扩展 API (BETA): pcb_PrimitiveComponent.getAll /
// getAllPinsByPrimitiveId, pcb_PrimitivePolyline.getAll('',11),
// getState_Polygon().getSource(), sys_Dialog.showInformationMessage,
// sys_IFrame.openIFrame, sys_Storage.setExtensionUserConfig.
'use strict';
const MIL = 25.4; // mil -> um

function state(obj, name) {
  const fn = obj && obj['getState_' + name];
  try { return typeof fn === 'function' ? fn.call(obj) : undefined; } catch (e) { return undefined; }
}
function polygonPoints(source) {
  // source: [x,y,'L',x,y,...] / ['R',x,y,w,h,ang,corner] / ['CIRCLE',cx,cy,r] 命令式数组 (mil)
  const pts = []; if (!Array.isArray(source)) return pts;
  let i = 0;
  const nums = k => { const o = []; while (i < source.length && o.length < k && typeof source[i] === 'number') o.push(source[i++]); return o; };
  while (i < source.length) {
    const tok = source[i];
    if (typeof tok === 'number') { const v = nums(2); if (v.length === 2) pts.push(v); }
    else if (tok === 'R') { i++; const v = nums(6); if (v.length >= 4) { const [x, y, w, h] = v; pts.push([x, y], [x + w, y], [x + w, y - h], [x, y - h]); } }
    else if (tok === 'CIRCLE') { i++; const v = nums(3); if (v.length >= 2) pts.push([v[0], v[1]]); }
    else if (tok === 'ARC') { i++; const v = nums(3); if (v.length === 3) pts.push([v[1], v[2]]); }
    else { i++; const v = nums(2); if (v.length === 2) pts.push(v); }
  }
  return pts.map(([x, y]) => [x * MIL, y * MIL]);
}

async function collectBoard(eda) {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) throw new Error('当前 PCB 没有器件: 先打开 PCB 页并导入/放置器件再跑预测');
  const components = [], pins = [], nets = {};
  for (const c of comps) {
    const id = String(state(c, 'PrimitiveId'));
    components.push({ id, x: (state(c, 'X') || 0) * MIL, y: (state(c, 'Y') || 0) * MIL,
                      rot: state(c, 'Rotation') || 0, layer: state(c, 'Layer') || 1,
                      designator: String(state(c, 'Designator') || state(c, 'Name') || '') });
    let pads = [];
    try { pads = (typeof c.getAllPins === 'function' ? await c.getAllPins()
                 : await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)) || []; } catch (e) { pads = []; }
    pads.forEach((pad, idx) => {
      const x = state(pad, 'X'), y = state(pad, 'Y');
      if (typeof x !== 'number' || typeof y !== 'number') return;
      const net = state(pad, 'Net') || '';
      const num = String(state(pad, 'PadNumber') ?? state(pad, 'Number') ?? idx + 1);
      pins.push({ comp: id, num, x: x * MIL, y: y * MIL, net });
      if (net) (nets[net] = nets[net] || []).push([x * MIL, y * MIL]);
    });
  }
  if (!pins.length) throw new Error('读不到焊盘坐标: 扩展 API 为 BETA, 请确认 EDA 版本并反馈');
  let boundary = [];
  try {
    const outlines = await eda.pcb_PrimitivePolyline.getAll('', 11);
    for (const o of outlines || []) {
      const poly = state(o, 'Polygon');
      const src = poly && typeof poly.getSource === 'function' ? poly.getSource() : poly;
      boundary = boundary.concat(polygonPoints(src));
    }
  } catch (e) { /* 无板框时 predict 用焊盘包围盒 */ }
  let layers = 2;
  try {
    const all = await eda.pcb_Layer.getAllLayers();
    const copper = (all || []).filter(l => {
      const t = String(state(l, 'LayerType') ?? l.layerType ?? l.type ?? '');
      return /TOP|BOTTOM|INNER/i.test(t);
    }).length;
    if (copper >= 2) layers = copper;
  } catch (e) { /* 默认 2 层, 与训练集主体一致 */ }
  const rules = {};
  try { // 规则 API 随版本变, 尽力而为, 读不到明标 unknown(不编造)
    const drc = eda.pcb_Drc || eda.pcb_Rule || eda.pcb_DesignRule;
    const cfg = drc && (drc.getConfig ? await drc.getConfig()
      : drc.getAllRules ? await drc.getAllRules() : null);
    const flat = JSON.stringify(cfg || {});
    const grab = re => { const m = flat.match(re); return m ? parseFloat(m[1]) : undefined; };
    const w = grab(/"(?:trackWidth|width|lineWidth)"\s*:\s*([\d.]+)/i);
    const c = grab(/"(?:clearance|spacing)"\s*:\s*([\d.]+)/i);
    if (w) rules.width_um = w * MIL; if (c) rules.clearance_um = c * MIL;
  } catch (e) { /* 规则未知, predict 明标 */ }
  return { layers, boundary, components, pins, nets, rules, keepouts: [] };
}

function formatResult(r) {
  // 打包后 oodReasonText 与本文件同脚本; Node 测试时从 predict.js 取
  const oodText = (typeof oodReasonText !== 'undefined') ? oodReasonText : require('./predict.js').oodReasonText;
  return [
    `快速档布通概率 p = ${r.p_fast_success.toFixed(3)}  (置信度 ${r.confidence_0_100.toFixed(1)}/100)`,
    `共形预测集 ${r.conformal_set} (q=0.6879, 名义 90%, 千板 test231 覆盖 0.883, 重复中位 0.897)`,
    r.ood && r.ood.ood ? `OOD 弃权: ${oodText(r.ood)}` : `OOD 检查通过 (score ${r.ood ? r.ood.score : '?'})`,
    r.rule_features && r.rule_features.rule_caution ? `规则: ${r.rule_features.rule_caution}` : `规则 pitch ${r.rule_features ? r.rule_features.rule_pitch_mm : '?'}mm`,
    `triage: ${r.triage_advice}`,
    `器件 ${r.components} / 焊盘 ${r.pins} / 铜层 ${r.layers}`,
    `拥塞热点约 (${(r.hotspot.x / 1000).toFixed(1)}mm, ${(r.hotspot.y / 1000).toFixed(1)}mm), RUDY ${r.hotspot.rudy.toFixed(2)} / 容量 ${r.cap.toFixed(2)}`,
    '',
    '口径: 44 结构特征 GBM, 千板版 train462 拟合, test231 AUC 0.851 (A档0.828)。器件级着色未校准, 只标热点。',
    '预测不准时系统弃权 ({0,1}), 不硬报。',
  ].join('\n');
}

async function runPredict(eda, predictFn, model) {
  const board = await collectBoard(eda);
  const r = predictFn(board, model);
  try {
    await eda.sys_Storage.setExtensionUserConfig('proute_last_result', JSON.stringify({
      p: r.p_fast_success, set: r.conformal_set, advice: r.triage_advice,
      components: r.components, pins: r.pins, layers: r.layers,
      hotspot: r.hotspot, cap: r.cap, rudy64: r.rudy64, ood: r.ood, rule_features: r.rule_features,
      extent: r.extent, boundary: (board.boundary && board.boundary.length >= 3) ? board.boundary : r.boundary_effective,
      pins_xy: board.pins.filter((_, i) => i % Math.ceil(board.pins.length / 2000 || 1) === 0).map(q => [q.x, q.y]),
      // 热图器件框垫底: 焊盘包围盒近似器件范围 (与 devdens 同口径), 位号读不到留空不编造
      comp_boxes: board.components.map(c => {
        const ps = board.pins.filter(q => q.comp === c.id);
        if (!ps.length) return null;
        const xs = ps.map(q => q.x), ys = ps.map(q => q.y);
        const pad = 400; // um, 框略大于焊盘群
        return { label: c.designator || '', x0: Math.min(...xs) - pad, x1: Math.max(...xs) + pad,
                 y0: Math.min(...ys) - pad, y1: Math.max(...ys) + pad };
      }).filter(Boolean),
    }));
    const opened = await eda.sys_IFrame.openIFrame('/iframe/index.html', 540, 640, 'proute-result', { title: 'pRoute 布线前预测' });
    if (!opened) throw new Error('iframe 未打开');
  } catch (e) {
    eda.sys_Dialog.showInformationMessage(formatResult(r), 'pRoute 布线前预测');
  }
  return r;
}

async function proutePredict() {
  try { await runPredict(eda, predict, MODEL); }
  catch (e) { eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute 布线前预测'); }
}
function about() {
  eda.sys_Dialog.showInformationMessage(
    'pRoute: 布线前预测 PCB 可布通性, 给校准置信度, 不准时弃权。\n' +
    '在 PCB 页点菜单「pRoute 布线前预测」运行, 纯本地计算, 不联网, 不改板。\n' +
    '仓库: github.com/haik-d/pRoute (#嘉立创EDA AI生态热身赛)', 'pRoute');
}
// 质检层 ExternalApi: 画板 AI/其他扩展/runApi 调用
//   await external.proute.annotate()      -> proute-qc/1 标注 JSON
//   await external.proute.recheck(prev)   -> 改后差分
// 依据 prodocs SYS_ExternalApi.register(namespace, apiName, callFn, help)
function registerQcApi(edaObj, predictFn, model, qc) {
  if (!edaObj || !edaObj.sys_ExternalApi || typeof edaObj.sys_ExternalApi.register !== 'function')
    return false;
  const annotate = async (opts) => {
    const board = await collectBoard(edaObj);
    return qc.qcAnnotate(board, predictFn(board, model), opts);
  };
  edaObj.sys_ExternalApi.register('proute', 'annotate', annotate, {
    title: 'pRoute 质检标注', description: '标注当前 PCB 最可能布不通处: p/共形集/findings/verdict(pass|revise|abstain)',
    params: [{ name: 'opts', type: 'object', description: '{mode: model|rule|both} 缺省 model', required: false }],
    returns: { type: 'Promise<object>', description: 'proute-qc/1 标注 JSON, 含 contract 输出契约' } });
  edaObj.sys_ExternalApi.register('proute', 'recheck', async (prev, opts) => {
    const board = await collectBoard(edaObj);
    return qc.qcRecheck(prev || {}, board, predictFn(board, model), opts);
  }, { title: 'pRoute 质检复检', description: '改布局后复检: p 差分与 findings 增减',
    params: [{ name: 'prev', type: 'object', description: '上次 annotate 返回的标注', required: true }],
    returns: { type: 'Promise<object>', description: 'proute-qc/1 recheck 差分 JSON' } });
  return true;
}
try { // 扩展主线程加载即注册; Node 测试环境无 eda/qc 全局则跳过
  if (typeof eda !== 'undefined' && typeof qcAnnotate !== 'undefined')
    registerQcApi(eda, predict, MODEL, { qcAnnotate, qcRecheck });
} catch (e) { /* 注册失败不挡菜单预测 */ }
if (typeof module !== 'undefined') module.exports = { collectBoard, formatResult, runPredict, polygonPoints, registerQcApi };
