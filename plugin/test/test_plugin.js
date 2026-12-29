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
