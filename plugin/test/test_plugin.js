// node test/test_plugin.js
'use strict';
const assert = require('assert');
const board = require('./sample_board.json');
const model = require('../src/model.js');
const { predict } = require('../src/predict.js');
const { collectBoard, runPredict, polygonPoints } = require('../src/index.js');

(async () => {
  // 1) 与 Python CLI 同板同结果: jlc_entry.py examples/sample.dsn -> p=0.067 {0} (千板版 rotate-fix 2026-12-29)
  const r = predict(board, model);
  assert(Math.abs(r.p_fast_success - 0.0672) < 0.001, r.p_fast_success);
  assert.strictEqual(r.conformal_set, '{0}');
  assert.strictEqual(Object.keys(r.features).length, 44);
  console.log('predict ok p=', r.p_fast_success.toFixed(4), r.conformal_set);

  // 2) 板框命令式数组解析
  const pts = polygonPoints([0, 0, 'L', 1000, 0, 1000, 500, 0, 500, 0, 0]);
  assert.strictEqual(pts.length, 5);
  assert.strictEqual(pts[1][0], 1000 * 25.4);
  console.log('polygon ok');

  // 3) mock eda: 器件/焊盘/板框/层 -> collect -> predict -> iframe
  const mkPad = (x, y, net, num) => ({
    getState_X: () => x, getState_Y: () => y, getState_Net: () => net, getState_PadNumber: () => num,
  });
  const comps = board.components.map(c => ({
    getState_PrimitiveId: () => c.id, getState_X: () => c.x / 25.4, getState_Y: () => c.y / 25.4,
    getState_Rotation: () => c.rot, getState_Layer: () => 1,
    getAllPins: async () => board.pins.filter(p => p.comp === c.id)
      .map(p => mkPad(p.x / 25.4, p.y / 25.4, p.net, p.num)),
  }));
  let stored = null, iframeArgs = null;
  const eda = {
    pcb_PrimitiveComponent: { getAll: async () => comps },
    pcb_PrimitivePolyline: { getAll: async () => [{
      getState_Polygon: () => ({ getSource: () => [0, 0, 'L', 60000 / 25.4, 0, 60000 / 25.4, 40000 / 25.4, 0, 40000 / 25.4, 0, 0] }),
    }] },
    pcb_Layer: { getAllLayers: async () => [{ layerType: 'TOP' }, { layerType: 'BOTTOM' }] },
    sys_Storage: { setExtensionUserConfig: async (k, v) => { stored = v; } },
    sys_IFrame: { openIFrame: async (...a) => { iframeArgs = a; return true; } },
    sys_Dialog: { showInformationMessage: () => { throw new Error('不应走对话框回退'); } },
  };
  const collected = await collectBoard(eda);
  assert.strictEqual(collected.components.length, 24);
  assert.strictEqual(collected.pins.length, 192);
  assert.strictEqual(collected.boundary.length, 5);
  const r2 = await runPredict(eda, predict, model);
  // mock 焊盘单网 (样本多网成员丢失) p 偏高, 只验链路通与量级
  assert(r2.p_fast_success > 0 && r2.p_fast_success < 1);
  assert(stored && JSON.parse(stored).rudy64.length === 4096);
  assert(JSON.parse(stored).pins_xy.length === 192); // 热图焊盘叠加层
  assert(JSON.parse(stored).comp_boxes.length === 24); // 热图器件框垫底
  // 热图回归(2026-12-27 实机空白): 相对峰值分档须分出多档, 按 cap 分档样本整图一档
  const peak = Math.max(...r.rudy64);
  const bands = new Set(r.rudy64.map(v => v <= 0 ? 0 : v < .25*peak ? 1 : v < .5*peak ? 2 : v < .75*peak ? 3 : 4));
  assert(bands.size >= 3, 'heatmap bands ' + [...bands]);
  assert.strictEqual(iframeArgs[0], '/iframe/index.html');
  console.log('mock eda ok p=', r2.p_fast_success.toFixed(4), '(单网口径, 与多网样本 0.0672 差见 README)');

  // 4) 空板报错明说
  await assert.rejects(collectBoard({ pcb_PrimitiveComponent: { getAll: async () => [] } }), /没有器件/);
  console.log('empty board ok');
  // 5) OOD 长条板强制弃权 (STM32Ruler 155x30mm 型)
  const strip = JSON.parse(JSON.stringify(board));
  strip.boundary = [[0,0],[155000,0],[155000,30000],[0,30000]];
  const r3 = predict(strip, model);
  assert.strictEqual(r3.ood.ood, true, JSON.stringify(r3.ood));
  assert.strictEqual(r3.conformal_set, '{0,1}');
  assert(r3.rule_features && r3.rule_features.rule_known === false);
  console.log('ood strip ok', r3.ood.geometry_reason, 'set', r3.conformal_set);
  console.log('ALL PASS');
})().catch(e => { console.error(e); process.exit(1); });
// 6) 质检层: annotate 同 schema + ExternalApi 注册(mock)
(async () => {
  const { qcAnnotate, qcRecheck } = require('../src/qc.js');
  const { registerQcApi } = require('../src/index.js');
  const ann = qcAnnotate(board, predict(board, model));
  assert.strictEqual(ann.schema, 'proute-qc/1');
  assert.strictEqual(ann.verdict, 'revise'); // p=0.067 {0}
  assert(ann.findings.some(f => f.id === 'low_p'));
  assert(ann.findings.some(f => f.kind === 'congestion_hotspot_uncalibrated'));
  const re = qcRecheck(ann, board, predict(board, model));
  assert.strictEqual(re.p_delta, 0);
  const registered = {};
  const mockEda = { sys_ExternalApi: { register: (ns, name, fn, help) => { registered[ns + '.' + name] = { fn, help }; } },
    pcb_PrimitiveComponent: { getAll: async () => [] } };
  assert.strictEqual(registerQcApi(mockEda, predict, model, { qcAnnotate, qcRecheck }), true);
  assert(registered['proute.annotate'] && registered['proute.recheck']);
  assert.strictEqual(registerQcApi({}, predict, model, { qcAnnotate, qcRecheck }), false);
  console.log('qc annotate/recheck/ExternalApi ok verdict=', ann.verdict, 'findings=', ann.findings.map(f=>f.id).join(','));
})().catch(e => { console.error(e); process.exit(1); });
// 7) 输出契约 + 规则模式开关 (与 qc_agent.py 同口径, 样本 rule_score=0.277)
(async () => {
  const { qcAnnotate, qcRecheck } = require('../src/qc.js');
  const r = predict(board, model);
  const ann = qcAnnotate(board, r);
  assert.strictEqual(ann.mode, 'model'); assert.strictEqual(ann.abstain, false);
  assert.strictEqual(ann.contract.contract_version, 1);
  assert.deepStrictEqual(ann.contract.verdict_enum, ['pass', 'revise', 'abstain']);
  assert(ann.contract.calibrated_fields.includes('p_fast_success'));
  assert(ann.findings.every(f => ann.contract.finding_required_fields.every(k => k in f)));
  const rule = qcAnnotate(board, r, { mode: 'rule' });
  assert.strictEqual(rule.p_fast_success, null); assert.strictEqual(rule.conformal_set, null);
  assert(Math.abs(rule.rule_score - 0.277) < 0.001, rule.rule_score);
  assert.strictEqual(rule.verdict, 'revise');
  assert.deepStrictEqual(rule.contract.calibrated_fields, []);
  const both = qcAnnotate(board, r, { mode: 'both' });
  assert.strictEqual(both.rule_agreement, 'agree'); assert.strictEqual(both.p_fast_success, 0.067);
  assert.strictEqual(qcRecheck(rule, board, r).rule_score_delta, 0);
  assert.throws(() => qcAnnotate(board, r, { mode: 'x' }), /mode/);
  console.log('qc contract/rule-mode ok rule_score=', rule.rule_score);
})().catch(e => { console.error(e); process.exit(1); });
// 8) 回归: 共形集 {0,1} 非 OOD 必须 abstain, 不能 revise (2026-12-26 实机前核出)
(async () => {
  const { qcAnnotate } = require('../src/qc.js');
  const r = predict(board, model);
  const fake = { ...r, p_fast_success: 0.378, conformal_set: '{0,1}', ood: { ood: false } };
  const ann = qcAnnotate(board, fake);
  assert.strictEqual(ann.verdict, 'abstain'); assert.strictEqual(ann.abstain, true);
  console.log('abstain-band ok verdict=', ann.verdict);
})().catch(e => { console.error(e); process.exit(1); });

// 9) 热图标记回归: 焊盘点/热点十字须放大加白描边, 图注按实际绘制写
(async () => {
  const fs = require('fs'), path = require('path');
  const html = fs.readFileSync(path.join(__dirname, '../iframe/index.html'), 'utf8');
  assert(html.includes('arc(X(x), Y(y), 1.15'), 'pin marker size');
  assert(html.includes('comp_boxes'), 'component boxes under heat');
  assert(html.includes("rgba(255,255,255,.9)"), 'hotspot halo');
  assert(html.includes('pinsDrawn.length'), 'caption counts drawn pins');
  assert(html.includes('热点在图外，未标'), 'caption honest when hotspot outside');
  console.log('heatmap markers ok');
})().catch(e => { console.error(e); process.exit(1); });

// 10) 黑色 C UI 回归: 四态判定句 + 弃权带位置(q=0.6879) + 大 p 随判定变色
(async () => {
  const fs = require('fs'), path = require('path');
  const html = fs.readFileSync(path.join(__dirname, '../iframe/index.html'), 'utf8');
  for (const s of ['大概率能布通。直接跑快速档。', '大概率布不通。先改布局。', '拿不准。先跑快速档。', '这块板超出经验范围。不给判定。'])
    assert(html.includes(s), 'four-state headline ' + s);
  for (const s of ['预测集 {1}', '预测集 {0}', '预测集 {0,1} · 弃权', "chip: '弃权'"])
    assert(html.includes(s), 'four-state chip ' + s);
  assert(html.includes('left: 32.66%') && html.includes('width: 34.68%'), 'abstain band 0.33-0.67');
  // 黑色 C 版 (2026-12-28 HK 选定): 黑底大 p, 颜色随判定绿/橙/红, 苹果字体栈
  assert(html.includes('id="bigp"'), 'black-C big p');
  for (const c of ['body.pass { --accent: #30d158; }', 'body.abstain { --accent: #ff9f0a; }', 'body.revise { --accent: #ff453a; }'])
    assert(html.includes(c), 'verdict color ' + c);
  assert(html.includes('-apple-system, "PingFang SC"'), 'apple font stack');
  assert(html.includes('background: #101014'), 'black background');
  console.log('black-C UI ok');
})().catch(e => { console.error(e); process.exit(1); });

// 11) 回归: 实机读不到板框时热图范围须用 predict extent, 焊盘/热点不能被过滤成 0
(async () => {
  const fs = require('fs'), path = require('path');
  const noBd = JSON.parse(JSON.stringify(board)); noBd.boundary = [];
  const r = predict(noBd, model);
  assert(r.extent && r.extent.x1 > r.extent.x0 && r.extent.y1 > r.extent.y0, 'extent present');
  assert(noBd.pins.every(p => p.x >= r.extent.x0 && p.x <= r.extent.x1 && p.y >= r.extent.y0 && p.y <= r.extent.y1), 'all pins in extent');
  assert(r.hotspot.x >= r.extent.x0 && r.hotspot.x <= r.extent.x1 && r.hotspot.y >= r.extent.y0 && r.hotspot.y <= r.extent.y1, 'hotspot in extent');
  const html = fs.readFileSync(path.join(__dirname, '../iframe/index.html'), 'utf8');
  assert(html.includes('r.extent'), 'iframe uses extent');
  assert(html.includes('Math.min(195,'), 'heat height capped for footer');
  console.log('extent/no-boundary ok pins=', noBd.pins.length);
})().catch(e => { console.error(e); process.exit(1); });

// 12) A 深底版回归 (2026-12-28 HK 选定): 深色内嵌区 + inferno + 四档图例 + 未校准图注
(async () => {
  const fs = require('fs'), path = require('path');
  const html = fs.readFileSync(path.join(__dirname, '../iframe/index.html'), 'utf8');
  assert(html.includes('heatwrap') && html.includes('#0a0a12'), 'dark inset');
  assert(html.includes('INFERNO'), 'inferno scale');
  for (const t of ['<25% 峰值', '25–50%', '50–75%', '>75% 峰值'])
    assert(html.includes(t.replace('<','&lt;').replace('>','&gt;')) || html.includes(t), 'legend tier ' + t);
  assert(html.includes('四档按这块板的峰值分。没有校准。'), 'legend uncalibrated');
  assert(html.includes('图做过平滑，数值没改'), 'caption smoothing');
  assert(!html.includes('#d3e0ec'), 'old three-tier muted gone');
  console.log('dark inferno heatmap ok');
})().catch(e => { console.error(e); process.exit(1); });

// 13) 回归: exceed=0 时 score 合起来超限也判 OOD (starfish 实机 p=0.142,
//     显示「有 0 个特征越界」却超出经验范围), reason 与文案须说清是 score 触发
(async () => {
  const fs = require('fs'), path = require('path');
  const ref = require('../src/ood.js');
  const { oodAssess, oodReasonText } = require('../src/predict.js');
  const { formatResult } = require('../src/index.js');
  const { qcAnnotate } = require('../src/qc.js');
  const bd = { boundary: [[0, 0], [50000, 0], [50000, 40000], [0, 40000]] };
  // 每特征往余量大的一侧偏 2.6 个 scale, 贴界内不越界, RMS 合起来超上限
  const f = {};
  for (const n of ref.features) {
    const st = ref.stats[n];
    const up = (st.hi - st.median) / st.scale, dn = (st.median - st.lo) / st.scale;
    const v = st.median + (up >= dn ? 1 : -1) * Math.min(2.6, Math.max(up, dn)) * st.scale;
    f[n] = st.log ? Math.expm1(v) : v;
  }
  const o = oodAssess(f, bd);
  assert.strictEqual(o.ood, true, JSON.stringify(o));
  assert.strictEqual(o.exceed, 0, JSON.stringify(o));
  assert(o.score > o.threshold_score, JSON.stringify(o));
  assert.deepStrictEqual(o.reason, ['score']);
  const want = `单个特征都没越界，合起来的偏离分数 ${o.score} 超过参考上限 ${o.threshold_score}`;
  assert.strictEqual(oodReasonText(o), want);
  // 旧结果无 reason 也按数值推, 不报 0 个越界
  assert.strictEqual(oodReasonText({ ...o, reason: undefined }), want);
  // index 对话框与 qc finding 同文案
  const r = { ...predict(board, model), ood: o, conformal_set: '{0,1}' };
  assert(formatResult(r).includes('OOD 弃权: ' + want), formatResult(r));
  assert(!formatResult(r).includes('越界特征 0 个'));
  const ann = qcAnnotate(board, r);
  assert.strictEqual(ann.findings.find(x => x.id === 'ood').detail, want);
  assert.strictEqual(ann.verdict, 'abstain');
  // iframe 独立页面同口径, 旧的无条件越界个数文案不许回来
  const html = fs.readFileSync(path.join(__dirname, '../iframe/index.html'), 'utf8');
  assert(html.includes('单个特征都没越界，合起来的偏离分数'), 'iframe score text');
  assert(html.includes("reason.includes('exceed')") && html.includes("reason.includes('geometry')"), 'iframe reason branches');
  assert(!html.includes("'有 ' + r.ood.exceed + ' 个特征越界' +"), 'iframe unconditional exceed gone');
  // exceed 单独触发: 中位特征只推 2 个刚过上界, score 不超限
  const med = {};
  for (const n of ref.features) { const st = ref.stats[n]; med[n] = st.log ? Math.expm1(st.median) : st.median; }
  const oEx = oodAssess({ ...med, devdens_p95: 4.1, devdens_p99: 5.1 }, bd);
  assert.deepStrictEqual(oEx.reason, ['exceed'], JSON.stringify(oEx));
  assert.strictEqual(oodReasonText(oEx), '有 2 个特征越界');
  // geometry 单独触发 + 多因并存
  const oGeo = oodAssess(med, { boundary: [[0, 0], [155000, 0], [155000, 30000], [0, 30000]] });
  assert.deepStrictEqual(oGeo.reason, ['geometry'], JSON.stringify(oGeo));
  assert(oodReasonText(oGeo).includes('长宽比'));
  const oBoth = oodAssess(f, { boundary: [[0, 0], [155000, 0], [155000, 30000], [0, 30000]] });
  assert.deepStrictEqual(oBoth.reason, ['score', 'geometry'], JSON.stringify(oBoth));
  assert(oodReasonText(oBoth).startsWith(want + '；长宽比'), oodReasonText(oBoth));
  // 非 OOD reason 为空, 文案为空
  const oOk = oodAssess(med, bd);
  assert.strictEqual(oOk.ood, false); assert.deepStrictEqual(oOk.reason, []);
  assert.strictEqual(oodReasonText(oOk), '');
  console.log('ood reason ok score=', o.score, 'exceed=', o.exceed, 'reason=', o.reason.join(','));
})().catch(e => { console.error(e); process.exit(1); });

// 14) 可选 AI 改布局: 配置/解析/校验钳制, 无 key 不联网
(async () => {
  const ai = require('../src/ai.js');
  assert.deepStrictEqual(ai.aiConfigProblems(ai.normalizeAiConfig(null)),
    ['没填 API Key', '没填模型名', '没填 API 地址']);
  assert.strictEqual(ai.chatCompletionsUrl('https://api.example.com/v1/'),
    'https://api.example.com/v1/chat/completions');
  assert.strictEqual(ai.chatCompletionsUrl('https://api.example.com/v1/chat/completions'),
    'https://api.example.com/v1/chat/completions');
  assert(ai.aiConfigProblems(ai.normalizeAiConfig(
    { baseUrl: 'http://evil.example.com/v1', model: 'm', apiKey: 'k' })).some(s => s.includes('https')));
  assert.deepStrictEqual(ai.aiConfigProblems(ai.normalizeAiConfig(
    { baseUrl: 'http://localhost:11434/v1', model: 'm', apiKey: 'k' })), []);
  assert.throws(() => ai.normalizeAiConfig({ extraBody: '{bad' }), /JSON/);
  // 输入法把连字符吃成空格: 模型名空格还原连字符, 地址去空格
  assert.strictEqual(ai.normalizeAiConfig(
    { baseUrl: 'https://api.teamorouter.com /v1', model: 'claude-sonnet 5 -6', apiKey: 'k' }).model,
    'claude-sonnet-5-6');
  assert.strictEqual(ai.normalizeAiConfig(
    { baseUrl: 'https://api.teamorouter.com /v1', model: 'm', apiKey: 'k' }).baseUrl,
    'https://api.teamorouter.com/v1');
  assert.deepStrictEqual(ai.parseAiMoves('```json\n[{"id":"U1","dx_mm":1,"dy_mm":2}]\n```'),
    [{ id: 'U1', dx_mm: 1, dy_mm: 2 }]);
  assert.deepStrictEqual(ai.parseAiMoves('好的 {"moves":[{"id":"U2","dx_mm":0,"dy_mm":1}]}'),
    [{ id: 'U2', dx_mm: 0, dy_mm: 1 }]);
  assert.throws(() => ai.parseAiMoves('移不了'), /JSON/);
  const locked = JSON.parse(JSON.stringify(board));
  locked.components[0].locked = true; locked.components[1].designator = 'R1';
  const { applied, rejected } = ai.validateAiMoves(locked, [
    { id: 'U1', dx_mm: 1, dy_mm: 1 },          // 锁定
    { id: 'R1', dx_mm: 99, dy_mm: 0 },         // 位号命中, 钳制后出板或应用
    { id: 'NOPE', dx_mm: 1, dy_mm: 1 },        // 未知
    { id: 'U3', dx_mm: 0, dy_mm: 0 },          // 零移位
    { id: 'U3', dx_mm: 1, dy_mm: -1 },         // 应用
    { id: 'U3', dx_mm: 2, dy_mm: 2 },          // 重复
  ]);
  assert(applied.some(m => m.id === 'U3'));
  assert(rejected.some(r => r.why.includes('锁定')));
  assert(rejected.some(r => r.why.includes('未知')));
  assert(rejected.some(r => r.why.includes('重复')));
  for (const m of applied) assert(Math.abs(m.dx_mm) <= 10 && Math.abs(m.dy_mm) <= 10);
  const moved = ai.applyMovesToBoard(board, [{ id: 'U1', dx_mm: 1, dy_mm: 2 }]);
  assert.strictEqual(moved.components[0].x, board.components[0].x + 1000);
  assert(moved.pins.filter(p => p.comp === 'U1')
    .every((p, i) => p.x === board.pins.filter(q => q.comp === 'U1')[i].x + 1000));
  console.log('ai config/parse/validate ok applied=', applied.length, 'rejected=', rejected.length);
})().catch(e => { console.error(e); process.exit(1); });

// 15) AI 改布局全链路 mock: 无 key 不动板 / 取消不动板 / 确认写回+复检 / HTTP 错误不漏 key
(async () => {
  const { runAiRevise, formatAiResult } = require('../src/index.js');
  const { qcAnnotate, qcRecheck } = require('../src/qc.js');
  const mkEda = (storedCfg, replyText, status) => {
    const state = { requests: [], modifies: [], stored: {} };
    const comps = board.components.map(c => {
      const obj = { _x: c.x / 25.4, _y: c.y / 25.4,
        getState_PrimitiveId: () => c.id, getState_X: () => obj._x, getState_Y: () => obj._y,
        getState_Rotation: () => c.rot, getState_Layer: () => 1,
        getState_Designator: () => c.id, getState_PrimitiveLock: () => false,
        getAllPins: async () => board.pins.filter(p => p.comp === c.id).map(p => ({
          // 焊盘跟随器件当前位置平移
          getState_X: () => (p.x + (obj._x * 25.4 - c.x)) / 25.4,
          getState_Y: () => (p.y + (obj._y * 25.4 - c.y)) / 25.4,
          getState_Net: () => p.net, getState_PadNumber: () => p.num })) };
      return obj;
    });
    const byId = new Map(comps.map(c => [c.getState_PrimitiveId(), c]));
    const eda = {
      pcb_PrimitiveComponent: {
        getAll: async () => comps,
        modify: async (id, prop) => { state.modifies.push([id, prop]);
          const o = byId.get(id); o._x = prop.x; o._y = prop.y; return o; } },
      pcb_PrimitivePolyline: { getAll: async () => [{
        getState_Polygon: () => ({ getSource: () => [0, 0, 'L', 60000 / 25.4, 0, 60000 / 25.4, 40000 / 25.4, 0, 40000 / 25.4, 0, 0] }) }] },
      pcb_Layer: { getAllLayers: async () => [{ layerType: 'TOP' }, { layerType: 'BOTTOM' }] },
      sys_Storage: {
        getExtensionUserConfig: async k => k === 'proute_api_config' ? storedCfg : state.stored[k],
        setExtensionUserConfig: async (k, v) => { state.stored[k] = v; } },
      sys_ClientUrl: { request: async (url, method, data, options) => {
        state.requests.push({ url, method, data: JSON.parse(data), options });
        return { status: status || 200, text: async () => replyText }; } },
      sys_Dialog: { showInformationMessage: () => {} },
    };
    return { eda, state, comps };
  };
  const cfg = JSON.stringify({ baseUrl: 'https://api.example.com/v1', model: 'test-model', apiKey: 'test-key-123' });
  const okReply = JSON.stringify({ model: 'test-model', usage: { total_tokens: 42 },
    choices: [{ message: { content: '[{"id":"U1","dx_mm":-2,"dy_mm":-2},{"id":"U8","dx_mm":0,"dy_mm":4}]' } }] });
  // 无 key: 不联网不动板
  {
    const { eda, state } = mkEda(null, okReply);
    const r = await runAiRevise(eda, predict, model, { qcAnnotate, qcRecheck });
    assert.strictEqual(r.status, 'no_config');
    assert.strictEqual(state.requests.length, 0); assert.strictEqual(state.modifies.length, 0);
    assert(formatAiResult(r).includes('API 设置'));
  }
  // 取消确认: 调了模型但不动板
  {
    const { eda, state } = mkEda(cfg, okReply);
    const r = await runAiRevise(eda, predict, model, { qcAnnotate, qcRecheck },
      { confirm: async () => false });
    assert.strictEqual(r.status, 'cancelled');
    assert.strictEqual(state.requests.length, 1); assert.strictEqual(state.modifies.length, 0);
    assert.strictEqual(state.requests[0].url, 'https://api.example.com/v1/chat/completions');
    assert.strictEqual(state.requests[0].options.headers.Authorization, 'Bearer test-key-123');
    assert(!state.requests[0].data.messages[1].content.includes('test-key-123'), 'prompt 不带 key');
  }
  // 确认: 写回 2 个器件, 复检出 p 差分, 摘要不带 key
  {
    const { eda, state, comps } = mkEda(cfg, okReply);
    const beforeX = comps[0]._x;
    const r = await runAiRevise(eda, predict, model, { qcAnnotate, qcRecheck },
      { confirm: async text => { assert(text.includes('U1')); return true; } });
    assert(['applied','rolled_back'].includes(r.status), JSON.stringify(r.status)); assert(r.trace[0].stage==='snapshot');
    assert.strictEqual(state.modifies.length, r.status==='rolled_back' ? 4 : 2);
    if (r.status==='rolled_back') assert(Math.abs(comps[0]._x - beforeX) < 1e-4, '回滚恢复原坐标');
    else assert(Math.abs(comps[0]._x - beforeX + 2000 / 25.4) < 1e-4);
    assert.strictEqual(typeof r.recheck.p_delta, 'number');
    assert(formatAiResult(r).includes('复检 p') || formatAiResult(r).includes('回滚'));
    assert(!JSON.stringify(state.stored).includes('test-key-123'), '存储摘要不带 key');
    console.log('ai revise mock ok p', r.recheck.p_before, '->', r.recheck.p_after);
  }
  // HTTP 错误: 报错且不漏 key
  {
    const { eda } = mkEda(cfg, 'bad key test-key-123', 401);
    await assert.rejects(runAiRevise(eda, predict, model, { qcAnnotate, qcRecheck },
      { confirm: async () => true }),
      e => /HTTP 401/.test(e.message) && !e.message.includes('test-key-123'));
  }
  // 设置页与菜单回归
  const fs = require('fs'), path = require('path');
  const settings = fs.readFileSync(path.join(__dirname, '../iframe/settings.html'), 'utf8');
  for (const s of ['id="baseUrl"', 'id="model"', 'id="apiKey"', 'type="password"',
                   'proute_api_config', 'deleteExtensionUserConfig', '外部交互', '完成（保存并关闭）',
                   '关闭（不保存）', "closeIFrame('proute-api-settings')"])
    assert(settings.includes(s), 'settings ' + s);
  const ext = JSON.parse(fs.readFileSync(path.join(__dirname, '../extension.json'), 'utf8'));
  const fns = ext.headerMenus.pcb[0].menuItems.map(m => m.registerFn);
  assert.deepStrictEqual(fns, ['proutePredict', 'prouteAiRevise', 'prouteApiSettings', 'about']);
  console.log('ai revise chain/settings/menu ok');
})().catch(e => { console.error(e); process.exit(1); });

// 16) 加载弹窗进度 + thinking 自动重试 (v0.3.2, 2026-12-29 实机: 点了没反应/DS 思考耗尽)
(async () => {
  const ai = require('../src/ai.js');
  const { runAiRevise, makeAiProgressUi } = require('../src/index.js');
  const { qcAnnotate, qcRecheck } = require('../src/qc.js');
  const fs = require('fs'), path = require('path');
  // thinking 写法归一
  assert.deepStrictEqual(ai.normalizeThinking({ thinking: 'disabled' }),
    { thinking: { type: 'disabled' } });
  assert.deepStrictEqual(ai.normalizeThinking({ thinking: false }),
    { thinking: { type: 'disabled' } });
  assert.deepStrictEqual(ai.normalizeThinking({ thinking: { type: 'disabled' } }),
    { thinking: { type: 'disabled' } });
  assert(ai.thinkingDisabled({ thinking: 'disabled' }));
  assert(!ai.thinkingDisabled(null));
  const cfg0 = ai.normalizeAiConfig({ baseUrl: 'https://api.example.com/v1',
    model: 'deepseek-flash-1214', apiKey: 'k', extraBody: '{"thinking":"disabled"}' });
  const payload0 = ai.buildChatPayload(cfg0, 'p');
  assert.deepStrictEqual(payload0.thinking, { type: 'disabled' });
  assert.strictEqual(payload0.max_tokens, 8000);
  // 正文为空 -> 自动关思考重试一次, 第二次带 thinking disabled
  {
    const bodies = [], stages = [];
    const replies = [
      JSON.stringify({ model: 'm', choices: [{ finish_reason: 'length',
        message: { content: '', reasoning_content: '想了很久' } }] }),
      JSON.stringify({ model: 'm', choices: [{ finish_reason: 'stop',
        message: { content: '[{"id":"U1","dx_mm":-2,"dy_mm":-2}]' } }] }),
    ];
    const r = await ai.callAiModel(null,
      { baseUrl: 'https://api.example.com/v1', model: 'm', apiKey: 'k' }, 'prompt',
      { request: async (url, method, data) => { bodies.push(JSON.parse(data));
          return { status: 200, text: async () => replies[bodies.length - 1] }; },
        onProgress: async s => stages.push(s) });
    assert.strictEqual(r.attempts, 2); assert(r.thinkingDisabledRetry);
    assert(!('thinking' in bodies[0]));
    assert.deepStrictEqual(bodies[1].thinking, { type: 'disabled' });
    assert.deepStrictEqual(stages, ['retrying']);
  }
  // 已关思考仍为空: 不重试, 报错带 finish_reason
  {
    let calls = 0;
    await assert.rejects(ai.callAiModel(null,
      { baseUrl: 'https://api.example.com/v1', model: 'm', apiKey: 'k',
        extraBody: { thinking: { type: 'disabled' } } }, 'prompt',
      { request: async () => { calls++; return { status: 200, text: async () =>
          JSON.stringify({ choices: [{ finish_reason: 'length', message: { content: '' } }] }) }; } }),
      /finish_reason=length/);
    assert.strictEqual(calls, 1);
  }
  // 加载弹窗: 打开/阶段写 storage/确认前关/写回重开/最后关
  {
    const events = [], stored = {};
    const eda = {
      sys_Storage: { setExtensionUserConfig: async (k, v) => { stored[k] = v; } },
      sys_IFrame: {
        openIFrame: async (file, w, h, id) => { events.push(['open', file, id]); return true; },
        closeIFrame: async id => { events.push(['close', id]); return true; },
      },
    };
    const ui = makeAiProgressUi(eda);
    await ui.start('deepseek-flash-1214');
    await ui.onProgress('requesting');
    await ui.onProgress('confirming');
    await ui.onProgress('applying');
    await ui.close();
    assert.deepStrictEqual(events.map(e => e[0]), ['open', 'close', 'open', 'close']);
    assert.strictEqual(events[0][1], '/iframe/loading.html');
    const prog = JSON.parse(stored.proute_ai_progress);
    assert.strictEqual(prog.stage, 'applying');
    assert.strictEqual(prog.model, 'deepseek-flash-1214');
    assert(prog.startedAt > 0);
    const loading = fs.readFileSync(path.join(__dirname, '../iframe/loading.html'), 'utf8');
    for (const s of ['proute_ai_progress', 'requesting', 'retrying', '已等', '确认弹窗出现前板子不会动'])
      assert(loading.includes(s), 'loading ' + s);
  }
  // runAiRevise 阶段顺序 (mock eda 同第 15 组形状, 简化: 只验进度回调被调)
  {
    const stages = [];
    const comps = board.components.map(c => {
      const obj = { _x: c.x / 25.4, _y: c.y / 25.4,
        getState_PrimitiveId: () => c.id, getState_X: () => obj._x, getState_Y: () => obj._y,
        getState_Rotation: () => c.rot, getState_Layer: () => 1,
        getState_Designator: () => c.id, getState_PrimitiveLock: () => false,
        getAllPins: async () => board.pins.filter(p => p.comp === c.id).map(p => ({
          getState_X: () => (p.x + (obj._x * 25.4 - c.x)) / 25.4,
          getState_Y: () => (p.y + (obj._y * 25.4 - c.y)) / 25.4,
          getState_Net: () => p.net, getState_PadNumber: () => p.num })) };
      return obj;
    });
    const byId = new Map(comps.map(c => [c.getState_PrimitiveId(), c]));
    const eda = {
      pcb_PrimitiveComponent: { getAll: async () => comps,
        modify: async (id, prop) => { const o = byId.get(id); o._x = prop.x; o._y = prop.y; return o; } },
      pcb_PrimitivePolyline: { getAll: async () => [{
        getState_Polygon: () => ({ getSource: () => [0, 0, 'L', 60000 / 25.4, 0, 60000 / 25.4, 40000 / 25.4, 0, 40000 / 25.4, 0, 0] }) }] },
      pcb_Layer: { getAllLayers: async () => [{ layerType: 'TOP' }, { layerType: 'BOTTOM' }] },
      sys_Storage: { getExtensionUserConfig: async () => null,
        setExtensionUserConfig: async () => {} },
      sys_ClientUrl: { request: async () => ({ status: 200, text: async () =>
        JSON.stringify({ model: 'm', choices: [{ message: {
          content: '[{"id":"U1","dx_mm":-2,"dy_mm":-2}]' } }] }) }) },
    };
    const r = await runAiRevise(eda, predict, model, { qcAnnotate, qcRecheck }, {
      config: { baseUrl: 'https://api.example.com/v1', model: 'm', apiKey: 'k' },
      confirm: async () => true,
      onProgress: async s => stages.push(s),
    });
    assert(['applied','rolled_back'].includes(r.status)); assert(r.trace && r.trace[0].stage==='snapshot');
    assert.deepStrictEqual(stages,
      ['reading', 'annotating', 'calibrating', 'requesting', 'validating', 'confirming', 'applying', 'rechecking']);
  }
  console.log('loading progress/thinking retry ok');
})().catch(e => { console.error(e); process.exit(1); });


// 17) 疏散计划提示词 + 校验禁区 (v0.3.3, 2026-12-29 实机 qwen 移 C1-C8 p 越改越低)
(() => {
  const ai = require('../src/ai.js');
  const { qcAnnotate } = require('../src/qc.js');
  const ann = qcAnnotate(board, predict(board, model));
  const plan = ai.buildEvacuationPlan(board, ann);
  assert(plan.primary_hotspot_mm.length === 2);
  assert(plan.candidates.length === 6);
  assert(plan.target_center_mm.length === 2);
  assert(plan.forbidden.some(x => x.includes('只移 candidates')));
  assert(plan.forbidden.some(x => x.includes('热点')));
  const prompt = ai.buildAiPrompt(board, ann);
  // B 版结构: 明文点名候选 + 方向幅度 + 禁区, 不加自检清单
  for (const t of ['具体疏散指令', '只移热点邻近 6 个器件', '主方向幅度 2-6mm',
                   '次方向 0-5mm', '禁止:', '最多 6 个', '各象限焊盘数'])
    assert(prompt.includes(t), 'prompt ' + t);
  assert(!prompt.includes('自检'), 'prompt 不加自检清单');
  for (const c of plan.candidates)
    assert(prompt.includes(c.designator || c.id), 'prompt 点名 ' + c.id);
  // B 版宽范围: 主方向幅度下限 2 或贴边收窄, 上限到 6/5, 不是窄窗口
  assert(plan.candidates.some(c =>
    Math.max(Math.abs(c.dx_mm_range[1] - c.dx_mm_range[0]),
             Math.abs(c.dy_mm_range[1] - c.dy_mm_range[0])) >= 3), '候选范围够宽');
  const u1 = plan.candidates.find(c => c.id === 'U1');
  assert(u1 && u1.dx_mm_range[1] <= 0 && u1.dy_mm_range[1] <= 0, 'U1 朝远离热点方向');
  const ok = ai.validateAiMoves(board,
    [{ id: 'U1', dx_mm: -2, dy_mm: -2 }, { id: 'U8', dx_mm: 0, dy_mm: 4 }], plan);
  assert.strictEqual(ok.applied.length, 2, JSON.stringify(ok));
  const bad = ai.validateAiMoves(board, [
    { id: 'U24', dx_mm: 2, dy_mm: 2 },
    { id: 'U1', dx_mm: 2, dy_mm: 2 },
    { id: 'U8', dx_mm: 0, dy_mm: 2.75 },
  ], plan);
  assert.strictEqual(bad.applied.length, 0, JSON.stringify(bad));
  assert(bad.rejected.some(x => x.why.includes('不在疏散候选')));
  assert(bad.rejected.some(x => x.why.includes('超出疏散方向范围')));
  assert(bad.rejected.some(x => x.why.includes('热点禁区') || x.why.includes('没离主热点更远')));
  // 回归: v0.3.4 实机 5 个移位全 dx=-6 堆叠, 预览 p 变差; 同向量须拦
  const samePlan = JSON.parse(JSON.stringify(plan));
  samePlan.candidates.find(c => c.id === 'U14').dx_mm_range = [2, 4];
  samePlan.candidates.find(c => c.id === 'U14').dy_mm_range = [0, 2];
  const same = ai.validateAiMoves(board, [
    { id: 'U9', dx_mm: 3, dy_mm: 1 }, { id: 'U14', dx_mm: 3, dy_mm: 1 }], samePlan);
  assert.strictEqual(same.applied.length, 1, JSON.stringify(same));
  assert(same.rejected.some(x => x.why.includes('没错开')));
  console.log('evacuation plan prompt/validation ok target=', plan.emptiest_quadrant,
    plan.target_center_mm, 'candidates=', plan.candidates.map(c => c.id).join(','));
  // 回归: 实机重建板读不到板框时热点不能 NaN (v0.3.3 实机主热点 NaN,NaN)
  const noBd = JSON.parse(JSON.stringify(board)); noBd.boundary = [];
  const annNoBd = qcAnnotate(noBd, predict(noBd, model));
  assert(annNoBd.board_mm.every(Number.isFinite), JSON.stringify(annNoBd.board_mm));
  const hot = annNoBd.findings.filter(f => f.cell_mm);
  assert(hot.length && hot.every(f => f.cell_mm.every(Number.isFinite)), JSON.stringify(hot));
  const planNoBd = ai.buildEvacuationPlan(noBd, annNoBd);
  assert(planNoBd.primary_hotspot_mm.every(Number.isFinite), JSON.stringify(planNoBd.primary_hotspot_mm));
  assert(planNoBd.candidates.every(c => Number.isFinite(c.distance_to_hotspot_mm)));
  assert(!ai.buildAiPrompt(noBd, annNoBd).includes('NaN'), 'prompt no NaN');
  const nanPlan = ai.buildEvacuationPlan(board,
    { findings: [{ id: 'hotspot_0', cell_mm: [NaN, NaN] }] });
  assert(nanPlan.primary_hotspot_mm.every(Number.isFinite), 'NaN finding ignored');
  const nanBad = ai.validateAiMoves(board, [{ id: 'U1', dx_mm: -2, dy_mm: -2 }],
    { ...plan, primary_hotspot_mm: [NaN, NaN] });
  assert.strictEqual(nanBad.applied.length, 0, JSON.stringify(nanBad));
  console.log('no-boundary hotspot/plan finite ok primary=', planNoBd.primary_hotspot_mm);
})();

// 18) 预览校准疏散计划 (v0.3.7): 本地模拟选 p 涨移位集, 范围收窄, 提示词明说校准
(() => {
  const ai = require('../src/ai.js');
  const { qcAnnotate } = require('../src/qc.js');
  const ann = qcAnnotate(board, predict(board, model));
  const plan = ai.buildEvacuationPlan(board, ann, predict, model);
  assert(plan.preview_search && plan.preview_search.evaluated > 0, JSON.stringify(plan.preview_search));
  if (plan.preview) {
    assert(plan.preview.p_after_simulated > plan.preview.p_before, JSON.stringify(plan.preview));
    assert(plan.candidates.length === plan.preview.moves.length);
    for (const c of plan.candidates) {
      assert(c.dx_mm_range[1] - c.dx_mm_range[0] <= 0.81, '校准范围收窄 ' + c.id);
      assert(c.dy_mm_range[1] - c.dy_mm_range[0] <= 0.81, '校准范围收窄 ' + c.id);
    }
    const prompt = ai.buildAiPrompt(board, ann, plan);
    assert(prompt.includes('本地模拟校准'), 'prompt 明说校准');
    assert(prompt.includes('靠近范围中心'), 'prompt 靠近中心');
  }
  console.log('preview-calibrated plan ok', JSON.stringify(plan.preview_search),
    plan.preview ? plan.candidates.map(c => c.id).join(',') : 'no-rise');
})();
