// pRoute 可选 AI 改布局: 用户自填 OpenAI 兼容 API, 模型只提移位 JSON,
// pRoute 确定性校验/钳制移位, 用户确认后才写回 EDA, 写后复检.
// 没填 key 时本模块不联网、不改板, 原预测功能不变.
// 网络走 eda.sys_ClientUrl.request (官方外部请求 API, 需用户开启扩展
// 外部交互权限, 且服务端须允许 CORS); Node 测试注入同形状 mock.
'use strict';
const AI_CONFIG_KEY = 'proute_api_config';
const AI_MAX_MOVES = 8;
const AI_MAX_SHIFT_MM = 10;
const AI_PLAN_MAX_MOVES = 6;
const AI_PLAN_MAX_SHIFT_MM = 6;

function normalizeAiConfig(raw) {
  let cfg = raw;
  if (typeof raw === 'string') { try { cfg = JSON.parse(raw); } catch (e) { cfg = null; } }
  if (!cfg || typeof cfg !== 'object') cfg = {};
  let extra = cfg.extraBody;
  if (typeof extra === 'string') {
    if (!extra.trim()) extra = null;
    else { try { extra = JSON.parse(extra); } catch (e) { throw new Error('高级参数不是合法 JSON 对象'); } }
  }
  if (extra != null && (typeof extra !== 'object' || Array.isArray(extra)))
    throw new Error('高级参数须是 JSON 对象');
  return {
    baseUrl: String(cfg.baseUrl || '').replace(/\s+/g, '').replace(/\/+$/, ''),
    // 输入法会把模型名里的连字符吃成空格 (实机 claude-sonnet-5-6 变
    // claude-sonnet 5 6), 模型 id 本身不含空格, 空格一律还原成连字符
    model: String(cfg.model || '').trim().replace(/\s+/g, '-').replace(/-+/g, '-'),
    apiKey: String(cfg.apiKey || '').trim(),
    extraBody: extra || null,
  };
}
function aiConfigProblems(cfg) {
  const problems = [];
  if (!cfg.apiKey) problems.push('没填 API Key');
  if (!cfg.model) problems.push('没填模型名');
  if (!cfg.baseUrl) problems.push('没填 API 地址');
  else if (!/^https:\/\//i.test(cfg.baseUrl) &&
           !/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(cfg.baseUrl))
    problems.push('API 地址须是 https:// 开头 (本机 localhost 可用 http)');
  return problems;
}
function chatCompletionsUrl(baseUrl) {
  const base = String(baseUrl || '').trim().replace(/\/+$/, '');
  return /\/chat\/completions$/i.test(base) ? base : base + '/chat/completions';
}
function redactSecret(text, secret) {
  let s = String(text == null ? '' : text);
  if (secret) s = s.split(secret).join('***');
  return s;
}

function boardExtentMm(board) {
  const boundary = (board.boundary || []).filter(q => q && Number.isFinite(q[0]) && Number.isFinite(q[1]));
  const pts = boundary.length >= 2 ? boundary
    : (board.pins || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).map(p => [p.x, p.y]);
  if (!pts.length) return { x0: 0, x1: 0, y0: 0, y1: 0 };
  const xs = pts.map(q => q[0] / 1000), ys = pts.map(q => q[1] / 1000);
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
}
function buildEvacuationPlan(board, annotation, predictFn, model) {
  const ext = boardExtentMm(board);
  const width = Math.max(ext.x1 - ext.x0, 0.001), height = Math.max(ext.y1 - ext.y0, 0.001);
  const cx = (ext.x0 + ext.x1) / 2, cy = (ext.y0 + ext.y1) / 2;
  const quadrants = [
    { name: '左下', center_mm: [ext.x0 + width / 4, ext.y0 + height / 4], pins: 0 },
    { name: '右下', center_mm: [ext.x0 + width * 3 / 4, ext.y0 + height / 4], pins: 0 },
    { name: '左上', center_mm: [ext.x0 + width / 4, ext.y0 + height * 3 / 4], pins: 0 },
    { name: '右上', center_mm: [ext.x0 + width * 3 / 4, ext.y0 + height * 3 / 4], pins: 0 },
  ];
  for (const pin of board.pins || []) {
    const q = (pin.x / 1000 >= cx ? 1 : 0) + (pin.y / 1000 >= cy ? 2 : 0);
    quadrants[q].pins++;
  }
  const hotspots = (annotation.findings || [])
    .filter(f => Array.isArray(f.cell_mm) && f.cell_mm.length >= 2 &&
      Number.isFinite(+f.cell_mm[0]) && Number.isFinite(+f.cell_mm[1]))
    .map(f => ({ id: f.id, cell_mm: [+f.cell_mm[0], +f.cell_mm[1]],
                 pins_in_cell: f.pins_in_cell || null }));
  const primary = hotspots[0] ? hotspots[0].cell_mm : [cx, cy];
  const cells = [];
  for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++)
    cells.push({ center_mm: [ext.x0 + width * (i + .5) / 4, ext.y0 + height * (j + .5) / 4], pins: 0 });
  for (const pin of board.pins || []) {
    const i = Math.min(3, Math.max(0, Math.floor((pin.x / 1000 - ext.x0) / width * 4)));
    const j = Math.min(3, Math.max(0, Math.floor((pin.y / 1000 - ext.y0) / height * 4)));
    cells[j * 4 + i].pins++;
  }
  const targetCell = [...cells].sort((a, b) => a.pins - b.pins ||
    Math.hypot(b.center_mm[0] - primary[0], b.center_mm[1] - primary[1]) -
    Math.hypot(a.center_mm[0] - primary[0], a.center_mm[1] - primary[1]))[0];
  const target = { name: (targetCell.center_mm[1] >= cy ? '上' : '下') +
      (targetCell.center_mm[0] >= cx ? '右' : '左') + '空区',
    center_mm: targetCell.center_mm, pins: targetCell.pins };
  const vx = target.center_mm[0] - primary[0], vy = target.center_mm[1] - primary[1];
  const sign = (v, span) => Math.abs(v) < span * 0.08 ? 0 : Math.sign(v);
  const sx = sign(vx, width), sy = sign(vy, height);
  const direction = [
    sx > 0 ? '向右' : (sx < 0 ? '向左' : '横向少动'),
    sy > 0 ? '向上' : (sy < 0 ? '向下' : '纵向少动'),
  ].join('、');
  const forbiddenRadius = Math.max(2, Math.min(width, height) / 8);
  // B 版结构 (2026-12-29 Grok 多版对比最优): 主方向幅度 2-6mm、次方向 0-5mm 的
  // 明文宽范围, 模型在范围内自己定具体移位. 之前 F 版逐器件窄范围 (±1.25 围错开
  // 距离) 实测只勉强涨/仍降, 不再收窄; 同向量堆叠仍由校验拦.
  const axisRange = (pos, lo, hi, s, isMain) => {
    if (!s) return [-1, 1];
    const room = s > 0 ? hi - pos - 0.5 : pos - lo - 0.5;
    const cap = Math.max(0, Math.min(AI_PLAN_MAX_SHIFT_MM, room));
    if (!cap) return [0, 0];
    const min = isMain ? Math.min(2, cap) : 0;
    const max = isMain ? cap : Math.min(5, cap);
    const a = +(s * min).toFixed(2), b = +(s * Math.max(min, max)).toFixed(2);
    return [Math.min(a, b), Math.max(a, b)];
  };
  const candidates = board.components
    .filter(c => !c.locked && Number.isFinite(c.x) && Number.isFinite(c.y))
    .map(c => ({ c, d: Math.hypot(c.x / 1000 - primary[0], c.y / 1000 - primary[1]) }))
    .sort((a, b) => a.d - b.d)
    .slice(0, AI_PLAN_MAX_MOVES)
    .map(({ c, d }, i) => {
      const px = c.x / 1000, py = c.y / 1000;
      const radial = d > 0.01 ? [(px - primary[0]) / d, (py - primary[1]) / d] : [sx || 1, sy || 1];
      const tLen = Math.hypot(vx, vy) || 1;
      // 径向离热点为主, 朝空区为辅: 热点另一侧的器件不能跟热点处同方向移, 那会撞回热点
      const blend = [radial[0] + 0.45 * vx / tLen, radial[1] + 0.45 * vy / tLen];
      const csx = Math.abs(blend[0]) < 0.18 ? 0 : Math.sign(blend[0]);
      const csy = Math.abs(blend[1]) < 0.18 ? 0 : Math.sign(blend[1]);
      const stagger = Math.min(AI_PLAN_MAX_SHIFT_MM,
        Math.max([2, 3, 4, 5, 6, 3][i], Math.ceil(forbiddenRadius - d + 1)));
      const bLen = Math.hypot(blend[0], blend[1]) || 1;
      return {
        id: String(c.id), designator: c.designator || '',
        from_mm: [+px.toFixed(2), +py.toFixed(2)],
        distance_to_hotspot_mm: +d.toFixed(2),
        direction_sign: { dx: csx, dy: csy },
        dx_mm_range: axisRange(px, ext.x0, ext.x1, csx, Math.abs(blend[0]) >= Math.abs(blend[1])),
        dy_mm_range: axisRange(py, ext.y0, ext.y1, csy, Math.abs(blend[1]) > Math.abs(blend[0])),
        stagger_hint_mm: stagger,
      };
    });
  const plan = {
    note: '确定性疏散计划, 未校准。只约束移位方向和范围, 不保证 p 上涨, 改完以复检为准。',
    primary_hotspot_mm: primary.map(v => +v.toFixed(2)),
    hotspots,
    quadrant_pin_counts: quadrants.map(q => ({ name: q.name,
      center_mm: q.center_mm.map(v => +v.toFixed(2)), pins: q.pins })),
    emptiest_quadrant: target.name,
    target_cell_pins: target.pins,
    target_center_mm: target.center_mm.map(v => +v.toFixed(2)),
    evacuation_direction: direction,
    direction_sign: { dx: sx, dy: sy },
    max_moves: AI_PLAN_MAX_MOVES,
    max_axis_shift_mm: AI_PLAN_MAX_SHIFT_MM,
    forbidden_radius_mm: +forbiddenRadius.toFixed(2),
    candidates,
    forbidden: [
      '只移 candidates 里的器件, 其余器件一律不动',
      `最多移 ${AI_PLAN_MAX_MOVES} 个, 单轴不超过 ${AI_PLAN_MAX_SHIFT_MM}mm`,
      '每个移位必须让器件离主热点更远, 不许朝热点或横穿热点',
      `移后不许落进任一热点格 ${forbiddenRadius.toFixed(1)}mm 半径内`,
      '不许所有器件用同一个移位向量堆到一处, 按 stagger_hint_mm 错开距离',
      '不许移 locked 器件, 不许移出板, 不许反着 evacuation_direction 大移',
    ],
  };
  // 预览校准 (2026-12-30 反复测: 宽范围让模型自由选, Grok/qwen 在多块板上
  // p 越改越低; 本地贪心模拟在候选范围内选 p 涨的移位集, 再把范围收窄到
  // 模拟最优附近让模型定具体值。模拟用同一 predict, 不是布通保证。)
  if (typeof predictFn === 'function' && candidates.length) {
    try {
      const pBefore = predictFn(board, model).p_fast_success;
      const fracs = (board.pins || []).length > 2000 ? [0, 1] : [0, 0.5, 1];
      const options = candidates.map(c => {
        const vals = new Map();
        for (const fx of fracs) for (const fy of fracs) {
          const dx = +(c.dx_mm_range[0] + fx * (c.dx_mm_range[1] - c.dx_mm_range[0])).toFixed(2);
          const dy = +(c.dy_mm_range[0] + fy * (c.dy_mm_range[1] - c.dy_mm_range[0])).toFixed(2);
          vals.set(dx + ',' + dy, { id: c.id, dx_mm: dx, dy_mm: dy });
        }
        vals.set('0,0', { id: c.id, dx_mm: 0, dy_mm: 0 });
        return [...vals.values()];
      });
      const cache = new Map();
      const evaluatedSets = []; // 中心分涨过的移位集, 供稳健验收挑终选
      const centerScore = moves => {
        const nz = moves.filter(m => m.dx_mm || m.dy_mm);
        if (!nz.length) return pBefore;
        const key = nz.map(m => m.id + ':' + m.dx_mm + ',' + m.dy_mm).join('|');
        if (cache.has(key)) return cache.get(key);
        const val = validateAiMoves(board, nz, plan);
        let p = -1;
        if (val.applied.length === nz.length)
          p = predictFn(applyMovesToBoard(board, val.applied), model).p_fast_success;
        cache.set(key, p);
        if (p > pBefore) evaluatedSets.push({ moves: nz, p });
        return p;
      };
      // 稳健分: 树桩阈值尖, 模拟最优点挪 0.2mm p 就掉 (HiFi 实测 0.400->0.204)。
      // 模型在范围内自选具体值, 计划须在邻域扰动下仍涨才算校准成功。
      const score = moves => {
        let worst = centerScore(moves);
        if (worst < 0) return worst;
        for (let i = 0; i < moves.length; i++) {
          if (!moves[i].dx_mm && !moves[i].dy_mm) continue;
          for (const [ddx, ddy] of [[0.4, 0], [-0.4, 0], [0, 0.4], [0, -0.4]]) {
            const trial = moves.slice();
            trial[i] = { ...moves[i], dx_mm: +(moves[i].dx_mm + ddx).toFixed(2),
                         dy_mm: +(moves[i].dy_mm + ddy).toFixed(2) };
            const p = centerScore(trial);
            if (p >= 0 && p < worst) worst = p;
          }
        }
        return worst;
      };
      const starts = [
        candidates.map(c => ({ id: c.id,
          dx_mm: +((c.dx_mm_range[0] + c.dx_mm_range[1]) / 2).toFixed(2),
          dy_mm: +((c.dy_mm_range[0] + c.dy_mm_range[1]) / 2).toFixed(2) })),
        candidates.map(c => ({ id: c.id, dx_mm: 0, dy_mm: 0 })),
      ];
      // 单移扫描: 贪心路径未必经过好的单移集 (HiFi JP2 单移即涨)
      for (let i = 0; i < candidates.length; i++)
        for (const opt of options[i]) centerScore([opt]);
      let best = null;
      for (const start of starts) {
        if (cache.size > 500) break; // 模拟预算: 防大板搜索冻结 EDA
        let cur = start.map(m => ({ ...m })), curP = centerScore(cur);
        for (let pass = 0; pass < 2 && cache.size <= 500; pass++) {
          let improved = false;
          for (let i = 0; i < cur.length; i++) {
            for (const opt of options[i]) {
              const trial = cur.slice(); trial[i] = opt;
              const p = centerScore(trial);
              if (p > curP + 1e-9) { cur = trial; curP = p; improved = true; }
            }
          }
          if (!improved) break;
        }
        if (!best || curP > best.p) best = { moves: cur, p: curP };
      }
      // 稳健验收终选: 全集 + 各单移子集, 取扰动下仍涨的最好者
      // 中心分贪心会爬到尖峰 (扰动即掉), 终选从所有涨过的集合里挑:
      // 按中心分排序, 同器件集只留最好一个, 最多验 15 个的稳健分。
      const seen = new Set(); const finalists = [];
      for (const e of evaluatedSets.slice().sort((a, b) => b.p - a.p)) {
        const k = e.moves.map(m => m.id).sort().join(',');
        if (seen.has(k)) continue;
        seen.add(k); finalists.push(e.moves);
        if (finalists.length >= 15) break;
      }
      if (!finalists.length) finalists.push(best.moves);
      let robustBest = null;
      for (const f of finalists) {
        const rp = score(f);
        if (!robustBest || rp > robustBest.p) robustBest = { moves: f, p: rp };
      }
      best = robustBest;
      plan.preview_search = { p_before: +pBefore.toFixed(3),
        p_best_simulated: +best.p.toFixed(3), evaluated: cache.size, robust: true };
      if (best.p > pBefore + 0.005) {
        const chosen = best.moves.filter(m => m.dx_mm || m.dy_mm);
        const byId = new Map(chosen.map(m => [m.id, m]));
        plan.candidates = candidates.filter(c => byId.has(c.id)).map(c => {
          const m = byId.get(c.id);
          const narrow = (v, r) => [+Math.max(r[0], v - 0.4).toFixed(2),
                                     +Math.min(r[1], v + 0.4).toFixed(2)];
          return { ...c, dx_mm_range: narrow(m.dx_mm, c.dx_mm_range),
                   dy_mm_range: narrow(m.dy_mm, c.dy_mm_range),
                   stagger_hint_mm: +Math.hypot(m.dx_mm, m.dy_mm).toFixed(1),
                   simulated_move_mm: [m.dx_mm, m.dy_mm] };
        });
        plan.max_moves = plan.candidates.length;
        plan.preview = { p_before: +pBefore.toFixed(3), p_after_simulated: +best.p.toFixed(3),
          moves: chosen };
        plan.note = '疏散范围经本地模拟校准: 按下面范围移, 模拟 p 上涨; 仍以写回后复检为准。';
      }
    } catch (e) { plan.preview_error = String(e && e.message || e); }
  }
  return plan;
}
function buildAiPrompt(board, annotation, givenPlan) {
  // B 版结构 (Grok 多版对比最优, HiFi p 0.258->0.379): 明文点名候选器件 +
  // 明确方向幅度 + 禁区, 方向按本板疏散计划算; 不加输出前自检清单 (C 版实测
  // 两模型都改差). 之前整包 JSON 疏散计划的 F 版只勉强涨, 改明文分段.
  const ext = boardExtentMm(board);
  const compNets = {};
  for (const pin of board.pins || [])
    if (pin.net) (compNets[String(pin.comp)] = compNets[String(pin.comp)] || new Set()).add(pin.net);
  const components = {};
  for (const c of board.components) components[c.designator || String(c.id)] = {
    id: String(c.id),
    xy_mm: [+(c.x / 1000).toFixed(1), +(c.y / 1000).toFixed(1)],
    nets: [...(compNets[String(c.id)] || [])].sort(),
    ...(c.locked ? { locked: true } : {}),
  };
  const findings = (annotation.findings || []).map(f => ({
    id: f.id, severity: f.severity, kind: f.kind, detail: f.detail, action: f.action,
    ...(f.cell_mm ? { cell_mm: f.cell_mm, components: f.components, nets: f.nets } : {}),
  }));
  const plan = givenPlan || buildEvacuationPlan(board, annotation);
  const fmt = v => (+v).toFixed(1);
  const rangeText = r => `${fmt(r[0])}..${fmt(r[1])}`;
  const candidateLines = plan.candidates.map(c =>
    `- ${c.designator || c.id} (id ${c.id}, 现 ${c.from_mm}mm, 离热点 ${c.distance_to_hotspot_mm}mm): ` +
    `dx ${rangeText(c.dx_mm_range)}mm, dy ${rangeText(c.dy_mm_range)}mm, 错开参考 ${c.stagger_hint_mm}mm`);
  const quadrantText = plan.quadrant_pin_counts
    .map(q => `${q.name} ${q.pins} 焊盘`).join(', ');
  return [
    '你是画板 AI, 正在和 pRoute 质检层闭环改一块 PCB: pRoute 标注, 你移位, pRoute 复检布通概率 p。只提器件移位。',
    `板框 mm: x ${fmt(ext.x0)}..${fmt(ext.x1)}, y ${fmt(ext.y0)}..${fmt(ext.y1)}, ` +
    `${board.components.length} 器件, ${board.layers || 2} 铜层。坐标 +x 向右, +y 向上, locked 器件不许移。`,
    '当前质检标注: ' + JSON.stringify({
      p_fast_success: annotation.p_fast_success, conformal_set: annotation.conformal_set,
      verdict: annotation.verdict, findings }),
    `各象限焊盘数 (越少越空): ${quadrantText}。`,
    '器件表 (位号: id/当前坐标/所连网络): ' + JSON.stringify(components),
    `pRoute 具体疏散指令 (方向按本板热点和空区算): 主热点 [${plan.primary_hotspot_mm}]mm。` +
    `只移热点邻近 ${plan.candidates.length} 个器件 ` +
    plan.candidates.map(c => c.designator || c.id).join('/') +
    `, 朝${plan.emptiest_quadrant}中心 [${plan.target_center_mm}]mm 方向摊开 (${plan.evacuation_direction}), ` +
    (plan.preview ? `下面范围经本地模拟校准 (模拟 p ${plan.preview.p_before} -> ${plan.preview.p_after_simulated}), ` +
    '每个器件的 dx/dy 必须落在范围内并靠近范围中心, 不要贴边, ' :
    '每个器件的 dx/dy 必须落在下面给它的范围内, 主方向幅度 2-6mm、次方向 0-5mm, ') +
    '几个器件彼此摊开不要同向同量, 按错开参考拉开距离。\n' + candidateLines.join('\n'),
    '其余器件不要动。禁止: 移指令外器件、移 ' + (plan.max_moves + 1) + ' 个以上、' +
    `反着疏散方向大移、单轴超过 ${plan.max_axis_shift_mm}mm、全板摊开、` +
    `移后落进任一热点 ${plan.forbidden_radius_mm}mm 半径内、移后离主热点不更远、` +
    '所有器件用同一个移位向量堆到一处。',
    '改法要求: 疏散热点, 相连器件别拉太远, 拥挤区往空旷处摊开, 不推到板边, 不互相重叠。目标复检 p 上涨。',
    `只输出 JSON 数组, 最多 ${plan.max_moves} 个元素, ` +
    '元素 {"id":"器件id","dx_mm":1.5,"dy_mm":-2.0}, 移后器件中心仍在板内。不要解释, 不要 markdown。',
  ].join('\n');
}
function parseAiMoves(text) {
  const s = String(text || '').trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
  let parsed = null;
  try { parsed = JSON.parse(s); } catch (e) { /* 下面从正文里抠数组/对象 */ }
  if (parsed == null) {
    const m = s.match(/\[[\s\S]*\]/) || s.match(/\{[\s\S]*\}/);
    if (!m) throw new Error('模型没返回可解析的移位 JSON');
    try { parsed = JSON.parse(m[0]); } catch (e) { throw new Error('模型返回的移位 JSON 解析失败'); }
  }
  const moves = Array.isArray(parsed) ? parsed : parsed.moves;
  if (!Array.isArray(moves)) throw new Error('模型返回里没有移位数组');
  return moves;
}
function validateAiMoves(board, moves, plan) {
  const ext = boardExtentMm(board);
  const byId = new Map(board.components.map(c => [String(c.id), c]));
  const byDesignator = new Map();
  for (const c of board.components) {
    if (!c.designator) continue;
    if (!byDesignator.has(c.designator)) byDesignator.set(c.designator, []);
    byDesignator.get(c.designator).push(c);
  }
  const applied = [], rejected = [], seen = new Set();
  const candidateIds = plan && Array.isArray(plan.candidates)
    ? new Set(plan.candidates.map(c => String(c.id))) : null;
  const maxMoves = plan ? Math.min(AI_MAX_MOVES, plan.max_moves || AI_PLAN_MAX_MOVES) : AI_MAX_MOVES;
  const maxShift = plan ? Math.min(AI_MAX_SHIFT_MM, plan.max_axis_shift_mm || AI_PLAN_MAX_SHIFT_MM)
    : AI_MAX_SHIFT_MM;
  const clamp = v => Math.max(-maxShift, Math.min(maxShift, v));
  for (const m of (Array.isArray(moves) ? moves : []).slice(0, AI_MAX_MOVES * 2)) {
    if (applied.length >= maxMoves) { rejected.push({ move: m, why: `超过最多 ${maxMoves} 个` }); continue; }
    const key = String((m && (m.id ?? m.comp ?? m.designator)) || '');
    let comp = byId.get(key);
    if (!comp && byDesignator.has(key)) {
      const list = byDesignator.get(key);
      if (list.length === 1) comp = list[0];
      else { rejected.push({ move: m, why: '位号不唯一: ' + key }); continue; }
    }
    if (!comp) { rejected.push({ move: m, why: '未知器件: ' + key }); continue; }
    if (seen.has(String(comp.id))) { rejected.push({ move: m, why: '重复移同一器件' }); continue; }
    if (comp.locked) { rejected.push({ move: m, why: '器件已锁定' }); continue; }
    const dx = Number(m.dx_mm), dy = Number(m.dy_mm);
    if (!Number.isFinite(dx) || !Number.isFinite(dy)) { rejected.push({ move: m, why: 'dx_mm/dy_mm 不是数字' }); continue; }
    const cdx = clamp(dx), cdy = clamp(dy);
    if (cdx === 0 && cdy === 0) { rejected.push({ move: m, why: '移位为零' }); continue; }
    const nx = comp.x / 1000 + cdx, ny = comp.y / 1000 + cdy;
    if (nx < ext.x0 || nx > ext.x1 || ny < ext.y0 || ny > ext.y1) {
      rejected.push({ move: m, why: '移后出板' }); continue;
    }
    if (plan) {
      if (candidateIds && !candidateIds.has(String(comp.id))) {
        rejected.push({ move: m, why: '不在疏散候选里: ' + (comp.designator || comp.id) }); continue;
      }
      const cand = (plan.candidates || []).find(c => String(c.id) === String(comp.id));
      if (cand && (cdx < cand.dx_mm_range[0] - 1e-9 || cdx > cand.dx_mm_range[1] + 1e-9 ||
                   cdy < cand.dy_mm_range[0] - 1e-9 || cdy > cand.dy_mm_range[1] + 1e-9)) {
        rejected.push({ move: m, why: '移位超出疏散方向范围: ' + (comp.designator || comp.id) }); continue;
      }
      const hp = plan.primary_hotspot_mm || [];
      if (!(hp.length >= 2 && Number.isFinite(+hp[0]) && Number.isFinite(+hp[1]))) {
        rejected.push({ move: m, why: '疏散计划主热点坐标无效' }); continue;
      }
      if (hp.length >= 2) {
        const beforeD = Math.hypot(comp.x / 1000 - hp[0], comp.y / 1000 - hp[1]);
        const afterD = Math.hypot(nx - hp[0], ny - hp[1]);
        if (afterD <= beforeD + 0.25) {
          rejected.push({ move: m, why: '没离主热点更远: ' + (comp.designator || comp.id) }); continue;
        }
      }
      const inForbidden = (plan.hotspots || []).some(h => h.cell_mm &&
        Number.isFinite(+h.cell_mm[0]) && Number.isFinite(+h.cell_mm[1]) &&
        Math.hypot(nx - h.cell_mm[0], ny - h.cell_mm[1]) < (plan.forbidden_radius_mm || 0));
      if (inForbidden) {
        rejected.push({ move: m, why: '移后落进热点禁区: ' + (comp.designator || comp.id) }); continue;
      }
      if (applied.some(a => Math.abs(a.dx_mm - cdx) < 0.25 && Math.abs(a.dy_mm - cdy) < 0.25)) {
        rejected.push({ move: m, why: '移位向量与已接受移位相同, 没错开: ' + (comp.designator || comp.id) }); continue;
      }
    }
    seen.add(String(comp.id));
    applied.push({ id: String(comp.id), designator: comp.designator || '',
      dx_mm: +cdx.toFixed(3), dy_mm: +cdy.toFixed(3),
      from_mm: [+(comp.x / 1000).toFixed(6), +(comp.y / 1000).toFixed(6)],
      to_mm: [+nx.toFixed(6), +ny.toFixed(6)],
      clamped: cdx !== dx || cdy !== dy });
  }
  return { applied, rejected };
}
function applyMovesToBoard(board, applied) {
  const shift = new Map(applied.map(m => [m.id, [m.dx_mm * 1000, m.dy_mm * 1000]]));
  const components = board.components.map(c => {
    const d = shift.get(String(c.id));
    return d ? { ...c, x: c.x + d[0], y: c.y + d[1] } : { ...c };
  });
  const pins = board.pins.map(p => {
    const d = shift.get(String(p.comp));
    return d ? { ...p, x: p.x + d[0], y: p.y + d[1] } : { ...p };
  });
  // nets 成员坐标同步平移: 按原焊盘坐标逐个消费匹配, 保住一焊盘多网的成员表
  let nets = board.nets;
  if (nets) {
    const pool = board.pins.map((p, i) => ({ x: p.x, y: p.y, d: shift.get(String(p.comp)), used: false, i }));
    nets = {};
    for (const [name, members] of Object.entries(board.nets)) {
      nets[name] = members.map(([x, y]) => {
        const hit = pool.find(q => !q.used && Math.abs(q.x - x) < 1e-6 && Math.abs(q.y - y) < 1e-6);
        if (!hit) return [x, y];
        hit.used = true;
        return hit.d ? [x + hit.d[0], y + hit.d[1]] : [x, y];
      });
    }
  }
  return { ...board, components, pins, nets };
}

// thinking 参数各家写法不一: DeepSeek/腾讯/小米认 {"type":"disabled"},
// 用户在高级参数里写 "disabled" 或 false 也统一成这个形状再发.
function normalizeThinking(extra) {
  if (!extra || !('thinking' in extra)) return extra;
  const out = { ...extra };
  const t = out.thinking;
  if (typeof t === 'string') out.thinking = { type: t };
  else if (t === false) out.thinking = { type: 'disabled' };
  else if (t === true) out.thinking = { type: 'enabled' };
  return out;
}
function thinkingDisabled(extra) {
  const t = extra && extra.thinking;
  return t === 'disabled' || t === false || !!(t && t.type === 'disabled');
}
function buildChatPayload(cfg, prompt, opts) {
  const extra = normalizeThinking({ ...(cfg.extraBody || {}) });
  if (opts && opts.disableThinking) extra.thinking = { type: 'disabled' };
  const payload = {
    model: cfg.model,
    messages: [
      { role: 'system', content: '你只输出 JSON 数组，不解释。' },
      { role: 'user', content: prompt },
    ],
    // 推理模型思考也算进 max_tokens, 2000 容易全耗在思考上没正文; 上限不等于实际计费
    temperature: 0.2, max_tokens: 8000,
    ...extra,
  };
  if (opts && opts.disableThinking && !(payload.max_tokens >= 8000)) payload.max_tokens = 8000;
  // extraBody 不许覆盖模型与消息, 防误配把 key/提示词换掉
  payload.model = cfg.model;
  payload.messages = [
    { role: 'system', content: '你只输出 JSON 数组，不解释。' },
    { role: 'user', content: prompt },
  ];
  return payload;
}
async function postChat(edaObj, cfg, payload, deps) {
  const url = chatCompletionsUrl(cfg.baseUrl);
  const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + cfg.apiKey };
  let response;
  try {
    if (deps && typeof deps.request === 'function')
      response = await deps.request(url, 'POST', JSON.stringify(payload), { headers });
    else if (edaObj && edaObj.sys_ClientUrl && typeof edaObj.sys_ClientUrl.request === 'function')
      response = await edaObj.sys_ClientUrl.request(url, 'POST', JSON.stringify(payload), { headers });
    else if (typeof fetch === 'function')
      response = await fetch(url, { method: 'POST', headers, body: JSON.stringify(payload) });
    else throw new Error('当前环境没有可用的外部请求 API (sys_ClientUrl)');
  } catch (e) {
    throw new Error('调用模型失败: ' + redactSecret(e && e.message || e, cfg.apiKey) +
      '。查 API 地址、扩展外部交互权限是否开启、服务端是否允许 CORS。');
  }
  const text = typeof response.text === 'function' ? await response.text() : String(response || '');
  const status = response.status || 200;
  if (status < 200 || status >= 300)
    throw new Error(`模型接口 HTTP ${status}: ` + redactSecret(text.slice(0, 300), cfg.apiKey));
  let data;
  try { data = JSON.parse(text); } catch (e) { throw new Error('模型接口返回的不是 JSON'); }
  const choice = data.choices && data.choices[0];
  const msg = (choice && choice.message) || {};
  return {
    content: typeof msg.content === 'string' ? msg.content : '',
    reasoning: typeof msg.reasoning_content === 'string' ? msg.reasoning_content : '',
    finishReason: choice && choice.finish_reason || '',
    usage: data.usage || null, model: data.model || cfg.model,
  };
}
async function callAiModel(edaObj, config, prompt, deps) {
  const cfg = normalizeAiConfig(config);
  const problems = aiConfigProblems(cfg);
  if (problems.length) throw new Error(problems.join('；'));
  const first = await postChat(edaObj, cfg, buildChatPayload(cfg, prompt), deps);
  if (first.content.trim())
    return { content: first.content, usage: first.usage, model: first.model, attempts: 1 };
  // 正文为空: 多半推理把额度耗在思考上 (实机 DeepSeek 经中转即如此).
  // 没关过思考就自动关了重试一次, 不用用户自己去填高级参数.
  if (thinkingDisabled(cfg.extraBody))
    throw new Error('模型没返回文本内容 (已关思考, finish_reason=' + (first.finishReason || '?') +
      ')。换个模型再试。');
  if (deps && typeof deps.onProgress === 'function') {
    try { await deps.onProgress('retrying'); } catch (e) { /* 进度显示失败不挡重试 */ }
  }
  const second = await postChat(edaObj, cfg, buildChatPayload(cfg, prompt, { disableThinking: true }), deps);
  if (!second.content.trim())
    throw new Error('模型没返回文本内容 (关思考重试后仍为空, finish_reason=' +
      (second.finishReason || first.finishReason || '?') + ')。换个模型再试。');
  return { content: second.content, usage: second.usage, model: second.model,
           attempts: 2, thinkingDisabledRetry: true };
}

if (typeof module !== 'undefined') module.exports = {
  AI_CONFIG_KEY, AI_MAX_MOVES, AI_MAX_SHIFT_MM, AI_PLAN_MAX_MOVES, AI_PLAN_MAX_SHIFT_MM,
  normalizeAiConfig, aiConfigProblems, chatCompletionsUrl, redactSecret,
  buildEvacuationPlan, buildAiPrompt, parseAiMoves, validateAiMoves, applyMovesToBoard, callAiModel,
  normalizeThinking, thinkingDisabled, buildChatPayload,
};
