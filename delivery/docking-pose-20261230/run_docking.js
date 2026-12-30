#!/usr/bin/env node
/* 分子对接式候选姿势采样+聚类 vs 现贪心坐标上升, 离线对比 2026-12-30。
   同候选集/疏散范围 (buildEvacuationPlan 宽范围), 同 validateAiMoves 校验,
   同稳健分 (中心 p 与每器件 ±0.4mm 单轴扰动 p 的最小值)。
   对接版: 每候选器件姿势库 (0.8mm 网格 + 随机 40) -> 单姿势打分 ->
   按移位向量聚类 (半径 1.2mm) 留每簇最好 -> 每器件 top6 簇代表 ->
   束搜索 (宽 24, 按已移器件集限流保多样) 组合 -> top15 终选稳健验收。
   旋转未含: 当前 AI 移位 schema 与写回只有 dx/dy, 旋转进不了插件, 单列说明。
   失败保留: p 不涨如实记。 */
const fs = require('fs'), path = require('path');
const ROOT = path.join(__dirname, '..', '..');
const ai = require(path.join(ROOT, 'plugin/src/ai.js'));
const pr = require(path.join(ROOT, 'plugin/src/predict.js'));
const model = require(path.join(ROOT, 'delivery/data/gbm_struct_model.json'));
const boards = JSON.parse(fs.readFileSync(path.join(__dirname, 'boards.json'), 'utf8'));

function rng(seed) { let s = seed >>> 0; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }
const r2 = v => +v.toFixed(2), r3 = v => +v.toFixed(3);

function makeScorer(board, plan, pBefore) {
  const cache = new Map(); let evals = 0;
  const center = moves => {
    const nz = moves.filter(m => m.dx_mm || m.dy_mm);
    if (!nz.length) return pBefore;
    const key = nz.map(m => m.id + ':' + m.dx_mm + ',' + m.dy_mm).sort().join('|');
    if (cache.has(key)) return cache.get(key);
    evals++;
    const val = ai.validateAiMoves(board, nz, plan);
    let p = -1;
    if (val.applied.length === nz.length)
      p = pr.predict(ai.applyMovesToBoard(board, val.applied), model).p_fast_success;
    cache.set(key, p); return p;
  };
  const robust = moves => {
    let worst = center(moves);
    if (worst < 0) return worst;
    for (let i = 0; i < moves.length; i++) {
      if (!moves[i].dx_mm && !moves[i].dy_mm) continue;
      for (const [ddx, ddy] of [[0.4,0],[-0.4,0],[0,0.4],[0,-0.4]]) {
        const t = moves.slice();
        t[i] = { ...moves[i], dx_mm: r2(moves[i].dx_mm + ddx), dy_mm: r2(moves[i].dy_mm + ddy) };
        const p = center(t);
        if (p >= 0 && p < worst) worst = p;
      }
    }
    return worst;
  };
  return { center, robust, evals: () => evals };
}

function docking(board, plan, pBefore, seed, polish) {
  const t0 = process.hrtime.bigint();
  const sc = makeScorer(board, plan, pBefore);
  const rand = rng(seed);
  // 姿势库 + 单姿势打分 + 聚类
  const repsPerCand = plan.candidates.map(c => {
    const poses = new Map();
    const axis = r => { const v = []; for (let x = r[0]; x <= r[1] + 1e-9; x += 0.8) v.push(r2(x));
      if (v[v.length-1] !== r2(r[1])) v.push(r2(r[1])); return v; };
    for (const dx of axis(c.dx_mm_range)) for (const dy of axis(c.dy_mm_range))
      if (dx || dy) poses.set(dx+','+dy, { id: c.id, dx_mm: dx, dy_mm: dy });
    for (let i = 0; i < 40; i++) {
      const dx = r2(c.dx_mm_range[0] + rand() * (c.dx_mm_range[1] - c.dx_mm_range[0]));
      const dy = r2(c.dy_mm_range[0] + rand() * (c.dy_mm_range[1] - c.dy_mm_range[0]));
      if (dx || dy) poses.set(dx+','+dy, { id: c.id, dx_mm: dx, dy_mm: dy });
    }
    const scored = [...poses.values()].map(m => ({ m, p: sc.center([m]) }))
      .filter(e => e.p >= 0).sort((a, b) => b.p - a.p);
    const reps = [];
    for (const e of scored) {
      if (reps.some(r => Math.hypot(r.m.dx_mm - e.m.dx_mm, r.m.dy_mm - e.m.dy_mm) < 1.2)) continue;
      reps.push(e); if (reps.length >= 6) break;
    }
    return reps.map(e => e.m);
  });
  // 束搜索组合
  let beam = [{ moves: [], p: pBefore }];
  plan.candidates.forEach((c, i) => {
    const next = [];
    for (const st of beam) {
      next.push(st);
      for (const rep of repsPerCand[i]) {
        const moves = [...st.moves, rep];
        next.push({ moves, p: sc.center(moves) });
      }
    }
    next.sort((a, b) => b.p - a.p);
    const perSet = new Map(); beam = [];
    for (const st of next) {
      if (st.p < 0) continue;
      const k = st.moves.map(m => m.id).sort().join(',');
      if ((perSet.get(k) || 0) >= 3) continue;
      perSet.set(k, (perSet.get(k) || 0) + 1);
      beam.push(st); if (beam.length >= 24) break;
    }
  });
  // 终选稳健验收 (同贪心: 同器件集留最好, 最多 15)
  const seen = new Set(); const finalists = [];
  for (const st of beam.slice().sort((a, b) => b.p - a.p)) {
    if (!st.moves.length) continue;
    const k = st.moves.map(m => m.id).sort().join(',');
    if (seen.has(k)) continue;
    seen.add(k); finalists.push(st);
    if (finalists.length >= 15) break;
  }
  let best = null;
  for (const f of finalists) {
    const rp = sc.robust(f.moves);
    if (!best || rp > best.robustP) best = { moves: f.moves, centerP: f.p, robustP: rp };
  }
  if (!best) best = { moves: [], centerP: pBefore, robustP: pBefore };
  let polishInfo = null;
  if (polish && best.moves.length) {
    // 贪心抛光: 在簇代表 + 原位之间逐器件换, 中心分上升才收 (混合版)
    const cur = new Map(best.moves.map(m => [m.id, m]));
    let curP = sc.center([...cur.values()]);
    for (let pass = 0; pass < 2; pass++) {
      let improved = false;
      plan.candidates.forEach((c, i) => {
        for (const opt of [...repsPerCand[i], null]) {
          const trial = new Map(cur);
          if (opt) trial.set(c.id, opt); else trial.delete(c.id);
          if (!trial.size) continue;
          const p = sc.center([...trial.values()]);
          if (p > curP + 1e-9) { cur.clear(); trial.forEach((v, k) => cur.set(k, v)); curP = p; improved = true; }
        }
      });
      if (!improved) break;
    }
    const moves = [...cur.values()];
    polishInfo = { centerP: curP, robustP: sc.robust(moves), moves };
    if (polishInfo.robustP > best.robustP) best = polishInfo;
  }
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  return { robust_p: r3(best.robustP), center_p: r3(best.centerP),
           delta_robust: r3(best.robustP - pBefore),
           calibrated: best.robustP > pBefore + 0.005,
           moves: best.moves.map(m => ({ id: m.id, dx_mm: m.dx_mm, dy_mm: m.dy_mm })),
           evals: sc.evals(), ms: Math.round(ms) };
}

const rows = [];
for (const [name, { board, ann }] of Object.entries(boards)) {
  const pBefore = pr.predict(board, model).p_fast_success;
  // 贪心: 插件原函数 (含其内部稳健终选), 计时
  let t0 = process.hrtime.bigint();
  const gPlan = ai.buildEvacuationPlan(board, ann, pr.predict, model);
  const gMs = Math.round(Number(process.hrtime.bigint() - t0) / 1e6);
  const greedy = { robust_p: gPlan.preview_search.p_best_simulated,
    delta_robust: r3(gPlan.preview_search.p_best_simulated - pBefore),
    calibrated: !!gPlan.preview, evals: gPlan.preview_search.evaluated, ms: gMs,
    moves: gPlan.preview ? gPlan.preview.moves : [] };
  const wide = ai.buildEvacuationPlan(board, ann); // 无 predictFn = 宽范围候选
  const dockSeeds = [1, 2, 3, 4, 5].map(s => docking(board, wide, pBefore, s, false));
  const dockPolish = docking(board, wide, pBefore, 1, true);
  const row = { board: name, comps: board.components.length, pins: board.pins.length,
    p_before: r3(pBefore), candidates: wide.candidates.map(c => c.designator),
    greedy, docking_seeds: dockSeeds, docking_polish_seed1: dockPolish };
  rows.push(row);
  const dBest = Math.max(...dockSeeds.map(d => d.robust_p));
  console.log(name, 'p', r3(pBefore), '| greedy robust', greedy.robust_p,
    greedy.calibrated ? '校准' : '未校准', greedy.evals + 'eval', gMs + 'ms',
    '| docking robust seeds', dockSeeds.map(d => d.robust_p).join('/'),
    'best', dBest, dockSeeds[0].evals + 'eval', dockSeeds[0].ms + 'ms',
    '| +polish', dockPolish.robust_p, dockPolish.evals + 'eval', dockPolish.ms + 'ms');
}
fs.writeFileSync(path.join(__dirname, 'results.json'),
  JSON.stringify({ date: '2026-12-30', note: '模拟 p, 非布通保证; 同候选/校验/稳健分', rows }, null, 1));
console.log('wrote results.json');
