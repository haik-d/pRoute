// pRoute 嘉立创EDA专业版扩展入口. PCB 页菜单「pRoute 布线前预测」点开跑.
// 读当前 PCB: 器件/焊盘(坐标+网络)/板框(layer 11)/铜层数, 预测纯本地计算,
// 不联网不写板. 可选 AI 改布局 (src/ai.js): 用户自填 key 才联网调模型,
// 移位经校验和用户确认后才写回, 写后复检; 没填 key 原功能不变.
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
                      locked: !!state(c, 'PrimitiveLock'),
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
    '弃权 ({0,1}) 就是拿不准: 这项我没把握, 你自己留个心。先跑快速档实测, 别把返工一周押在猜上。',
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

// ---- 可选 AI 改布局: 自填 key -> 模型提移位 -> 校验 -> 用户确认 -> 写回 -> 复检 ----
function aiModule() {
  // 打包后 ai.js 与本文件同脚本 (全局函数); Node 测试时 require
  if (typeof normalizeAiConfig !== 'undefined') return {
    AI_CONFIG_KEY, normalizeAiConfig, aiConfigProblems, buildEvacuationPlan, buildAiPrompt,
    parseAiMoves, validateAiMoves, applyMovesToBoard, callAiModel };
  return require('./ai.js');
}
async function loadAiConfig(edaObj, ai) {
  let raw = null;
  try { raw = await edaObj.sys_Storage.getExtensionUserConfig(ai.AI_CONFIG_KEY); } catch (e) { raw = null; }
  return ai.normalizeAiConfig(raw);
}
function confirmDialog(edaObj, content, title) {
  return new Promise(resolve => {
    const dlg = edaObj && edaObj.sys_Dialog;
    if (!dlg || typeof dlg.showConfirmationMessage !== 'function') return resolve(false);
    let settled = false;
    try {
      dlg.showConfirmationMessage(content, title, '应用移位', '取消', clicked => {
        if (!settled) { settled = true; resolve(!!clicked); }
      });
    } catch (e) { resolve(false); }
  });
}
async function applyMovesInEda(edaObj, applied) {
  const api = edaObj && edaObj.pcb_PrimitiveComponent;
  if (!api || typeof api.modify !== 'function')
    throw new Error('当前 EDA 版本没有 pcb_PrimitiveComponent.modify, 没法写回移位');
  const done = [];
  try {
    for (const m of applied) {
      const ret = await api.modify(m.id, { x: m.to_mm[0] * 1000 / MIL, y: m.to_mm[1] * 1000 / MIL });
      if (ret === undefined || ret === null) throw new Error('modify 没返回器件: ' + (m.designator || m.id));
      done.push(m);
    }
  } catch (e) {
    // 中途失败尽力回滚已移器件, 回滚结果如实报
    const rollbackFailed = [];
    for (const m of done) {
      try { await api.modify(m.id, { x: m.from_mm[0] * 1000 / MIL, y: m.from_mm[1] * 1000 / MIL }); }
      catch (e2) { rollbackFailed.push(m.designator || m.id); }
    }
    throw new Error(String(e && e.message || e) +
      (done.length ? `; 已回滚 ${done.length - rollbackFailed.length}/${done.length} 个` +
        (rollbackFailed.length ? `, 回滚失败: ${rollbackFailed.join(',')}` : '') : ''));
  }
  return done;
}
async function runAiRevise(edaObj, predictFn, model, qc, deps) {
  const ai = (deps && deps.ai) || aiModule();
  const progress = async stage => {
    if (deps && typeof deps.onProgress === 'function') {
      try { await deps.onProgress(stage); } catch (e) { /* 进度显示失败不挡主流程 */ }
    }
  };
  const cfg = (deps && deps.config) ? ai.normalizeAiConfig(deps.config) : await loadAiConfig(edaObj, ai);
  const problems = ai.aiConfigProblems(cfg);
  if (problems.length) return { status: 'no_config', problems };
  await progress('reading');
  const board = await collectBoard(edaObj);
  await progress('annotating');
  const before = predictFn(board, model);
  const ann = qc.qcAnnotate(board, before);
  await progress('calibrating');
  const plan = ai.buildEvacuationPlan(board, ann, predictFn, model);
  const prompt = ai.buildAiPrompt(board, ann, plan);
  await progress('requesting');
  const reply = await ai.callAiModel(edaObj, cfg, prompt,
    { ...(deps || {}), onProgress: progress });
  await progress('validating');
  const proposed = ai.parseAiMoves(reply.content);
  const { applied, rejected } = ai.validateAiMoves(board, proposed, plan);
  if (!applied.length) return { status: 'no_moves', before: ann, plan, proposed: proposed.length, rejected,
                                 model: reply.model, usage: reply.usage };
  const preview = predictFn(ai.applyMovesToBoard(board, applied), model);
  const lines = applied.map(m =>
    `${m.designator || m.id}: dx ${m.dx_mm}mm, dy ${m.dy_mm}mm` + (m.clamped ? ' (已钳制)' : ''));
  const confirmText = [
    `模型 ${reply.model} 提了 ${applied.length} 个移位${rejected.length ? `, ${rejected.length} 个被校验拦下` : ''}:`,
    `疏散: 主热点 ${plan.primary_hotspot_mm}mm 朝${plan.emptiest_quadrant} ${plan.evacuation_direction}, 只移候选器件`,
    ...lines, '',
    `p ${ann.p_fast_success.toFixed(3)} -> 预览 ${preview.p_fast_success.toFixed(3)} (模拟, 写回后实读复检为准)`,
    preview.p_fast_success < ann.p_fast_success
      ? '预览门禁: p 变差, 建议取消, 不保留这版改动。' : '预览门禁: p 未变差。',
    ann.verdict === 'abstain' ? '当前判定弃权: 拿不准, p 只作参考, 先实测再下单。' : '',
    '应用前建议先保存工程。应用后可在 EDA 里撤销。',
  ].filter(Boolean).join('\n');
  await progress('confirming');
  const confirmed = deps && typeof deps.confirm === 'function'
    ? await deps.confirm(confirmText) : await confirmDialog(edaObj, confirmText, 'pRoute AI 改布局');
  if (!confirmed) return { status: 'cancelled', before: ann, plan, applied, rejected,
                            p_preview: preview.p_fast_success, preview_gate: preview.p_fast_success < ann.p_fast_success ? 'reject' : 'accept', model: reply.model, usage: reply.usage };
  await progress('applying');
  // 事务快照: 写回前留原坐标, 复检变差自动回滚, 全程留痕
  const snapshot = applied.map(m => ({ id: m.id, designator: m.designator || '', from_mm: m.from_mm, to_mm: m.to_mm }));
  const trace = [{ stage: 'snapshot', at: new Date().toISOString(), moves: snapshot },
                 { stage: 'preview', p_before: ann.p_fast_success, p_preview: preview.p_fast_success }];
  await applyMovesInEda(edaObj, applied);
  trace.push({ stage: 'applied', at: new Date().toISOString(), count: applied.length });
  await progress('rechecking');
  const boardAfter = await collectBoard(edaObj);
  const after = predictFn(boardAfter, model);
  const recheck = qc.qcRecheck(ann, boardAfter, after);
  trace.push({ stage: 'recheck', p_before: recheck.p_before, p_after: recheck.p_after, p_delta: recheck.p_delta });
  let rolledBack = false, rollbackFailed = [];
  if (recheck.p_delta < 0) {
    // 复检变差不保留: 回滚到快照
    for (const m of snapshot) {
      try { await edaObj.pcb_PrimitiveComponent.modify(m.id, { x: m.from_mm[0] * 1000 / MIL, y: m.from_mm[1] * 1000 / MIL }); }
      catch (e) { rollbackFailed.push(m.designator || m.id); }
    }
    rolledBack = rollbackFailed.length === 0;
    trace.push({ stage: 'rollback', ok: rolledBack, failed: rollbackFailed });
  }
  const result = { status: rolledBack ? 'rolled_back' : 'applied', before: ann, plan, applied, rejected,
                   p_preview: preview.p_fast_success, recheck, snapshot, trace, rolled_back: rolledBack,
                   rollback_failed: rollbackFailed,
                   model: reply.model, usage: reply.usage };
  try {
    await edaObj.sys_Storage.setExtensionUserConfig('proute_last_ai_result', JSON.stringify({
      status: result.status, model: result.model, applied, rejected_count: rejected.length,
      p_before: recheck.p_before, p_after: recheck.p_after, p_delta: recheck.p_delta,
      verdict_before: recheck.verdict_before, verdict_after: recheck.verdict_after, trace }));
  } catch (e) { /* 存摘要失败不挡结果 */ }
  return result;
}
function formatAiResult(r) {
  if (r.status === 'no_config')
    return '还没配 API: ' + r.problems.join('；') + '。\n在菜单「pRoute -> API 设置」填自己的 key 后再跑。没配 key 时预测功能照常, 不联网。';
  if (r.status === 'no_moves')
    return `模型 ${r.model} 提了 ${r.proposed} 个移位, 全被校验拦下, 板子没动。\n` +
      r.rejected.map(x => '- ' + x.why).join('\n');
  if (r.status === 'cancelled') return '已取消, 板子没动。';
  if (r.status === 'rolled_back')
    return `复检 p ${r.recheck.p_before.toFixed(3)} -> ${r.recheck.p_after.toFixed(3)} 变差, 已回滚到改前快照, 这版不保留。记录已留痕。`;
  const rc = r.recheck;
  return [
    `已应用 ${r.applied.length} 个移位${r.rejected.length ? `, 拦下 ${r.rejected.length} 个` : ''} (模型 ${r.model})`,
    ...r.applied.map(m => `${m.designator || m.id}: dx ${m.dx_mm}mm, dy ${m.dy_mm}mm`),
    `复检 p ${rc.p_before.toFixed(3)} -> ${rc.p_after.toFixed(3)} (${rc.p_delta >= 0 ? '+' : ''}${rc.p_delta.toFixed(3)}), ` +
    `判定 ${rc.verdict_before} -> ${rc.verdict_after}`,
    rc.findings_resolved.length ? '已消除: ' + rc.findings_resolved.join(', ') : '',
    rc.findings_new.length ? '新出现: ' + rc.findings_new.join(', ') : '',
    'p 是快速档布通概率估计, 不是布通保证。改动可在 EDA 里撤销。',
  ].filter(Boolean).join('\n');
}
// 加载弹窗: 点菜单立刻打开, 阶段经 sys_Storage 传给 iframe/loading.html 轮询显示.
// 确认弹窗前关掉加载窗 (免得挡确认), 确认后写回/复检再打开. 全程失败都不挡主流程.
function makeAiProgressUi(edaObj) {
  const ID = 'proute-ai-loading';
  const startedAt = Date.now();
  let open = false, modelName = '';
  const writeStage = async stage => {
    try {
      await edaObj.sys_Storage.setExtensionUserConfig('proute_ai_progress',
        JSON.stringify({ stage, model: modelName, startedAt, updatedAt: Date.now() }));
    } catch (e) { /* 写不进去弹窗按本地计时显示 */ }
  };
  const openWin = async () => {
    if (open) return;
    try {
      const ok = await edaObj.sys_IFrame.openIFrame('/iframe/loading.html', 420, 300, ID,
        { title: 'pRoute AI 改布局' });
      open = ok !== false;
    } catch (e) { open = false; }
  };
  const closeWin = async () => {
    if (!open) return;
    open = false;
    try { await edaObj.sys_IFrame.closeIFrame(ID); } catch (e) { /* 用户已手动关 */ }
  };
  return {
    async start(model) { modelName = model || ''; await writeStage('starting'); await openWin(); },
    async onProgress(stage) {
      if (stage === 'confirming') { await closeWin(); return; }
      await writeStage(stage);
      await openWin();
    },
    close: closeWin,
  };
}
async function prouteAiRevise() {
  const ui = makeAiProgressUi(eda);
  try {
    const qc = (typeof qcAnnotate !== 'undefined') ? { qcAnnotate, qcRecheck } : require('./qc.js');
    // 先读配置拿模型名给弹窗显示; 没配 key 也先出弹窗再转设置页, 不再点了没反应
    let modelName = '';
    try { modelName = (await loadAiConfig(eda, aiModule())).model; } catch (e) { /* 配置坏 runAiRevise 会报 */ }
    await ui.start(modelName);
    const r = await runAiRevise(eda, predict, MODEL, qc, { onProgress: ui.onProgress });
    await ui.close();
    if (r.status === 'no_config') {
      eda.sys_Dialog.showInformationMessage(formatAiResult(r), 'pRoute AI 改布局');
      await prouteApiSettings();
      return;
    }
    eda.sys_Dialog.showInformationMessage(formatAiResult(r), 'pRoute AI 改布局');
    if (r.status === 'applied') { try { await runPredict(eda, predict, MODEL); } catch (e) {} }
  } catch (e) {
    await ui.close();
    eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute AI 改布局');
  }
}
async function prouteApiSettings() {
  try {
    const opened = await eda.sys_IFrame.openIFrame('/iframe/settings.html', 480, 720, 'proute-api-settings',
      { title: 'pRoute API 设置' });
    if (!opened) throw new Error('设置窗口没打开');
  } catch (e) {
    eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute API 设置');
  }
}

async function proutePredict() {
  try { await runPredict(eda, predict, MODEL); }
  catch (e) { eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute 布线前预测'); }
}
function about() {
  eda.sys_Dialog.showInformationMessage(
    'pRoute: 布线前预测 PCB 可布通性, 给校准置信度, 不准时弃权。\n' +
    '在 PCB 页点菜单「pRoute 布线前预测」运行, 纯本地计算, 不联网, 不改板。\n' +
    '可选: 「API 设置」填自己的 key 后, 「AI 按标注改布局」调模型提移位, 确认后写回并复检。\n' +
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
if (typeof module !== 'undefined') module.exports = { collectBoard, formatResult, runPredict, polygonPoints, registerQcApi,
  loadAiConfig, applyMovesInEda, runAiRevise, formatAiResult, makeAiProgressUi };
